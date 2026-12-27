import re

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class InviziaCRMEvent(models.Model):
    _name = 'invizia.crm.event'
    _description = 'Invizia Customer Event'
    _order = 'event_date desc, name'

    name = fields.Char(string='Event Name', required=True)
    partner_id = fields.Many2one(
        'res.partner', string='Customer', required=True, index=True,
        ondelete='cascade',
    )
    event_date = fields.Date(string='Event Date')
    venue = fields.Char(string='Venue')
    notes = fields.Text(string='Notes')
    guest_ids = fields.Many2many(
        'invizia.crm.guest', 'invizia_crm_event_guest_rel',
        'event_id', 'guest_id', string='Guests',
    )
    campaign_ids = fields.One2many(
        'whatsapp.automation.campaign', 'invizia_event_id', string='Campaigns',
    )
    guest_count = fields.Integer(compute='_compute_counts', string='Guests')
    campaign_count = fields.Integer(compute='_compute_counts', string='Campaigns')

    @api.constrains('partner_id', 'guest_ids')
    def _check_event_guest_customers(self):
        for event in self:
            if any(guest.partner_id != event.partner_id for guest in event.guest_ids):
                raise ValidationError('An event can only contain guests belonging to its customer.')

    @api.constrains('partner_id')
    def _check_campaign_customers(self):
        for event in self:
            if any(campaign.partner_id != event.partner_id for campaign in event.campaign_ids):
                raise ValidationError('An event customer cannot be changed while it has campaigns for another customer.')

    @api.depends('guest_ids', 'campaign_ids')
    def _compute_counts(self):
        for event in self:
            event.guest_count = len(event.guest_ids)
            event.campaign_count = len(event.campaign_ids)

    def action_create_campaign(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Create Campaign',
            'res_model': 'whatsapp.automation.campaign',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_partner_id': self.partner_id.id,
                'default_invizia_event_id': self.id,
            },
        }

    def action_view_campaigns(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Event Campaigns',
            'res_model': 'whatsapp.automation.campaign',
            'view_mode': 'list,form',
            'domain': [('invizia_event_id', '=', self.id)],
            'context': {
                'default_partner_id': self.partner_id.id,
                'default_invizia_event_id': self.id,
            },
        }


class InviziaCRMGuest(models.Model):
    _name = 'invizia.crm.guest'
    _description = 'Invizia Guest Contact'
    _order = 'name, id'

    name = fields.Char(string='Guest Name', required=True, index=True)
    partner_id = fields.Many2one(
        'res.partner', string='Customer', required=True, index=True,
        ondelete='cascade',
    )
    phone = fields.Char(string='WhatsApp Number', required=True, index=True)
    phone_normalized = fields.Char(
        string='Normalized Phone', compute='_compute_phone_normalized',
        store=True, index=True,
    )
    email = fields.Char(string='Email')
    event_ids = fields.Many2many(
        'invizia.crm.event', 'invizia_crm_event_guest_rel',
        'guest_id', 'event_id', string='Events',
    )
    notes = fields.Text(string='Notes')
    active = fields.Boolean(default=True)
    recipient_ids = fields.One2many(
        'whatsapp.automation.campaign.recipient', 'invizia_guest_id',
        string='Campaign Activity', readonly=True,
    )
    campaign_ids = fields.Many2many(
        'whatsapp.automation.campaign', compute='_compute_campaign_stats',
        string='Campaign History',
    )
    campaign_count = fields.Integer(compute='_compute_campaign_stats', string='Campaigns')
    last_activity = fields.Datetime(compute='_compute_campaign_stats', string='Last Sent')

    _sql_constraints = [
        (
            'customer_phone_unique',
            'unique(partner_id, phone_normalized)',
            'This phone number already exists in this customer\'s CRM contacts.',
        ),
    ]

    @api.constrains('phone')
    def _check_phone_has_digits(self):
        for guest in self:
            if not self.normalize_phone(guest.phone):
                raise ValidationError('Enter a valid phone number containing at least one digit.')

    @api.constrains('partner_id', 'event_ids')
    def _check_event_customers(self):
        for guest in self:
            if any(event.partner_id != guest.partner_id for event in guest.event_ids):
                raise ValidationError('A guest can only be linked to events belonging to the same customer.')

    @api.depends('phone')
    def _compute_phone_normalized(self):
        for guest in self:
            guest.phone_normalized = re.sub(r'\D', '', guest.phone or '') or False

    @api.depends('recipient_ids.campaign_id', 'recipient_ids.sent_at')
    def _compute_campaign_stats(self):
        for guest in self:
            campaigns = guest.recipient_ids.mapped('campaign_id')
            sent_dates = guest.recipient_ids.filtered('sent_at').mapped('sent_at')
            guest.campaign_ids = campaigns
            guest.campaign_count = len(campaigns)
            guest.last_activity = max(sent_dates) if sent_dates else False

    @api.model
    def normalize_phone(self, phone):
        return re.sub(r'\D', '', phone or '')


class WhatsAppCampaignCRM(models.Model):
    _inherit = 'whatsapp.automation.campaign'

    invizia_event_id = fields.Many2one(
        'invizia.crm.event', string='Event', index=True,
        domain="[('partner_id', '=', partner_id)]",
        help='Optional event this invitation campaign belongs to.',
    )

    def write(self, vals):
        result = super().write(vals)
        if {'partner_id', 'invizia_event_id'} & set(vals):
            self.mapped('recipient_ids')._sync_invizia_guest()
        return result

    @api.constrains('partner_id', 'invizia_event_id')
    def _check_invizia_event_customer(self):
        for campaign in self:
            if campaign.invizia_event_id and campaign.invizia_event_id.partner_id != campaign.partner_id:
                raise ValidationError('The selected event must belong to the selected customer.')


class WhatsAppCampaignRecipientCRM(models.Model):
    _inherit = 'whatsapp.automation.campaign.recipient'

    invizia_guest_id = fields.Many2one(
        'invizia.crm.guest', string='CRM Guest', index=True,
        ondelete='set null', readonly=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        recipients = super().create(vals_list)
        recipients._sync_invizia_guest()
        return recipients

    def write(self, vals):
        result = super().write(vals)
        if {'campaign_id', 'phone', 'name'} & set(vals):
            self._sync_invizia_guest()
        return result

    @api.model
    def action_sync_invizia_crm_guests(self):
        """Backfill CRM guest links for recipients created before CRM was installed."""
        self.search([])._sync_invizia_guest()
        return True

    def _sync_invizia_guest(self):
        Guest = self.env['invizia.crm.guest']
        for recipient in self:
            campaign = recipient.campaign_id
            customer = campaign.partner_id
            normalized = Guest.normalize_phone(recipient.phone)
            if not customer or not normalized:
                continue

            guest = Guest.search([
                ('partner_id', '=', customer.id),
                ('phone_normalized', '=', normalized),
            ], limit=1)

            event = campaign.invizia_event_id
            if not guest:
                guest = Guest.create({
                    'name': recipient.name or recipient.phone,
                    'partner_id': customer.id,
                    'phone': recipient.phone,
                    'event_ids': [(4, event.id)] if event else False,
                })
            else:
                updates = {}
                if not guest.name and recipient.name:
                    updates['name'] = recipient.name
                if event and event not in guest.event_ids:
                    updates['event_ids'] = [(4, event.id)]
                if updates:
                    guest.write(updates)

            if recipient.invizia_guest_id != guest:
                recipient.invizia_guest_id = guest.id


class ResPartnerInviziaCRM(models.Model):
    _inherit = 'res.partner'

    invizia_event_ids = fields.One2many('invizia.crm.event', 'partner_id', string='Invizia Events')
    invizia_guest_ids = fields.One2many('invizia.crm.guest', 'partner_id', string='Invizia Guests')
    invizia_campaign_ids = fields.One2many('whatsapp.automation.campaign', 'partner_id', string='Invizia Campaigns')
    invizia_event_count = fields.Integer(compute='_compute_invizia_crm_counts', string='Events')
    invizia_guest_count = fields.Integer(compute='_compute_invizia_crm_counts', string='Guests')
    invizia_campaign_count = fields.Integer(compute='_compute_invizia_crm_counts', string='Campaigns')

    @api.depends('invizia_event_ids', 'invizia_guest_ids', 'invizia_campaign_ids')
    def _compute_invizia_crm_counts(self):
        for partner in self:
            partner.invizia_event_count = len(partner.invizia_event_ids)
            partner.invizia_guest_count = len(partner.invizia_guest_ids)
            partner.invizia_campaign_count = len(partner.invizia_campaign_ids)

    def action_view_invizia_events(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Customer Events',
            'res_model': 'invizia.crm.event',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.id)],
            'context': {'default_partner_id': self.id},
        }

    def action_view_invizia_guests(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Customer Guests',
            'res_model': 'invizia.crm.guest',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.id)],
            'context': {'default_partner_id': self.id},
        }

    def action_view_invizia_campaigns(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Customer Campaigns',
            'res_model': 'whatsapp.automation.campaign',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.id)],
            'context': {'default_partner_id': self.id},
        }