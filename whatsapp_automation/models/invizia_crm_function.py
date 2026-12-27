"""Event master guest import and campaign-specific guest selection.

The old Event Function models have intentionally been removed. A campaign is
now the invitation/function (Haldi, Mandap, Lagn, Sangeet, etc.).
"""
import base64
import csv
import io
import json
import re

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class InviziaCRMEventMasterImportWizard(models.TransientModel):
    _name = 'invizia.crm.master.guest.import.wizard'
    _description = 'Import Event Master Guest List'

    event_id = fields.Many2one('invizia.crm.event', required=True, readonly=True)
    csv_file = fields.Binary(string='Guest CSV', required=True)
    filename = fields.Char()

    def action_import(self):
        self.ensure_one()
        if not self.csv_file:
            raise UserError('Please upload a CSV file.')
        try:
            content = base64.b64decode(self.csv_file).decode('utf-8-sig')
            reader = csv.DictReader(io.StringIO(content))
            headers = [(h or '').strip() for h in (reader.fieldnames or [])]
            if len(headers) < 2 or headers[0].lower() != 'name' or headers[1].lower() not in ('phone', 'mobile', 'mobile number', 'mobile no', 'phone no'):
                raise UserError('CSV must have Name as the first column and Phone/Mobile as the second column.')
            reader.fieldnames = headers
        except (UnicodeDecodeError, csv.Error, ValueError) as exc:
            raise UserError('Unable to read CSV: %s' % exc)

        Guest = self.env['invizia.crm.guest']
        created = updated = skipped = 0
        for row in reader:
            name = (row.get(headers[0]) or '').strip()
            phone = (row.get(headers[1]) or '').strip()
            normalized = Guest.normalize_phone(phone)
            if not name or not normalized:
                skipped += 1
                continue
            extra = {h: (row.get(h) or '').strip() for h in headers[2:]}
            guest = Guest.search([
                ('partner_id', '=', self.event_id.partner_id.id),
                ('phone_normalized', '=', normalized),
            ], limit=1)
            vals = {
                'name': name,
                'phone': phone,
                'event_ids': [(4, self.event_id.id)],
                'master_csv_data': json.dumps(extra, ensure_ascii=False),
            }
            if guest:
                guest.write(vals)
                updated += 1
            else:
                vals['partner_id'] = self.event_id.partner_id.id
                Guest.create(vals)
                created += 1
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {
                'title': 'Master Guest Import',
                'message': '%s new guest(s), %s updated, %s skipped. Existing campaign delivery history is preserved.' % (created, updated, skipped),
                'type': 'success', 'sticky': True,
            },
        }


class InviziaCRMEventImportAction(models.Model):
    _inherit = 'invizia.crm.event'

    def action_import_master_guests(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Import Master Guest List',
            'res_model': 'invizia.crm.master.guest.import.wizard',
            'view_mode': 'form', 'target': 'new',
            'context': {'default_event_id': self.id},
        }


class InviziaCRMGuestMasterData(models.Model):
    _inherit = 'invizia.crm.guest'

    master_csv_data = fields.Text(string='Master CSV Custom Data', copy=True, help='Original extra columns from the Event Master CSV, stored as JSON.')


class InviziaCampaignGuestSelectionWizard(models.TransientModel):
    _name = 'invizia.crm.campaign.guest.select.wizard'
    _description = 'Select Event Guests for Campaign'

    campaign_id = fields.Many2one('whatsapp.automation.campaign', required=True, readonly=True)
    event_id = fields.Many2one(related='campaign_id.invizia_event_id', readonly=True)
    partner_id = fields.Many2one(related='campaign_id.partner_id', readonly=True)
    guest_ids = fields.Many2many(
        'invizia.crm.guest', 'invizia_campaign_guest_wiz_rel',
        'wizard_id', 'guest_id', string='Master Guests',
        domain="[('event_ids', 'in', [event_id]), ('partner_id', '=', partner_id), ('active', '=', True)]",
    )
    personalization_mode = fields.Selection([
        ('csv', 'Use Master CSV Columns'),
        ('manual', 'Manual Invitation Values'),
    ], default='csv', required=True, string='Personalization')
    manual_invitation_type = fields.Char(string='Invitation Type', help='Example: Sajoda, Sarvo, or any custom value.')
    manual_invitation_date = fields.Date(string='Invitation Date')

    @api.model
    def default_get(self, field_names):
        values = super().default_get(field_names)
        campaign_id = values.get('campaign_id') or self.env.context.get('default_campaign_id')
        if campaign_id and 'guest_ids' in field_names:
            campaign = self.env['whatsapp.automation.campaign'].browse(campaign_id)
            selected = campaign.recipient_ids.filtered('invizia_selected').mapped('invizia_guest_id')
            values['guest_ids'] = [(6, 0, selected.ids)]
        return values

    def action_add_guests(self):
        self.ensure_one()
        campaign = self.campaign_id
        if campaign.state == 'sending':
            raise UserError('Pause the campaign before changing its guest selection.')
        if not self.guest_ids:
            raise UserError('Select at least one guest from the Master Guest List.')
        campaign.write({'invizia_personalization_mode': self.personalization_mode})
        Recipient = self.env['whatsapp.automation.campaign.recipient']
        Guest = self.env['invizia.crm.guest']
        selected_guest_ids = set(self.guest_ids.ids)
        # Deselect pending/failed guests removed from the selection. Sent history is immutable.
        for old_recipient in campaign.recipient_ids.filtered(lambda r: r.invizia_selected and r.status in ('pending', 'failed')):
            if old_recipient.invizia_guest_id and old_recipient.invizia_guest_id.id not in selected_guest_ids:
                old_recipient.write({'invizia_selected': False})
        existing = {
            Guest.normalize_phone(phone): rec
            for rec, phone in ((r, r.phone) for r in campaign.recipient_ids)
            if Guest.normalize_phone(phone)
        }
        added = updated = skipped = 0
        for guest in self.guest_ids:
            key = Guest.normalize_phone(guest.phone)
            if not key:
                skipped += 1
                continue
            data = {}
            try:
                data = json.loads(guest.master_csv_data or '{}')
                if not isinstance(data, dict):
                    data = {}
            except (TypeError, ValueError):
                data = {}
            if self.personalization_mode == 'manual':
                data['invitation_type'] = self.manual_invitation_type or ''
                if self.manual_invitation_date:
                    data['invitation_date'] = fields.Date.to_string(self.manual_invitation_date)
            if key in existing:
                recipient = existing[key]
                if recipient.status in ('sent', 'sending'):
                    skipped += 1
                    continue
                recipient.write({
                    'name': guest.name, 'invizia_guest_id': guest.id,
                    'dynamic_data': json.dumps(data, ensure_ascii=False),
                    'invizia_selected': True,
                    'invizia_personalization_mode': self.personalization_mode,
                    'invizia_invitation_type': self.manual_invitation_type if self.personalization_mode == 'manual' else False,
                    'invizia_invitation_date': self.manual_invitation_date if self.personalization_mode == 'manual' else False,
                })
                updated += 1
            else:
                recipient = Recipient.create({
                    'campaign_id': campaign.id, 'name': guest.name,
                    'phone': guest.phone, 'invizia_guest_id': guest.id,
                    'dynamic_data': json.dumps(data, ensure_ascii=False),
                    'status': 'pending', 'invizia_selected': True,
                    'invizia_personalization_mode': self.personalization_mode,
                    'invizia_invitation_type': self.manual_invitation_type if self.personalization_mode == 'manual' else False,
                    'invizia_invitation_date': self.manual_invitation_date if self.personalization_mode == 'manual' else False,
                })
                existing[key] = recipient
                added += 1
        if added or updated:
            if campaign.state not in ('sending', 'paused'):
                campaign.write({'state': 'ready'})
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {
                'title': 'Campaign Guest Selection',
                'message': '%s added, %s updated, %s skipped. Only selected guests are eligible for this Event campaign.' % (added, updated, skipped),
                'type': 'success', 'sticky': False,
            },
        }


class WhatsAppCampaignInviziaSelection(models.Model):
    _inherit = 'whatsapp.automation.campaign'

    invizia_personalization_mode = fields.Selection([
        ('csv', 'Master CSV Columns'), ('manual', 'Manual Invitation Values'),
    ], string='Default Personalization', default='csv')

    def action_select_invizia_guests(self):
        self.ensure_one()
        if not self.invizia_event_id:
            raise UserError('Select an Event before choosing guests.')
        return {
            'type': 'ir.actions.act_window',
            'name': 'Select Campaign Guests',
            'res_model': 'invizia.crm.campaign.guest.select.wizard',
            'view_mode': 'form', 'target': 'new',
            'context': {'default_campaign_id': self.id, 'default_personalization_mode': self.invizia_personalization_mode or 'csv'},
        }

    def _invizia_sendable_recipients(self):
        self.ensure_one()
        recipients = self.recipient_ids
        if self.invizia_event_id:
            recipients = recipients.filtered('invizia_selected')
        return recipients

    def action_send_campaign(self):
        for campaign in self:
            if campaign.invizia_event_id and not campaign._invizia_sendable_recipients():
                raise UserError('Select guests from the Event Master Guest List before sending this campaign.')
        return super().action_send_campaign()

    def action_create_scheduled_batch(self):
        self.ensure_one()
        if self.invizia_event_id:
            allowed = self._invizia_sendable_recipients()
            if not allowed:
                raise UserError('Select guests from the Event Master Guest List before scheduling a batch.')
            domain = [
                ('campaign_id', '=', self.id), ('status', '=', 'pending'),
                ('batch_id', '=', False), ('invizia_selected', '=', True),
            ]
            recipients = self.env['whatsapp.automation.campaign.recipient'].search(domain, order='id', limit=self.schedule_recipient_count)
            if not recipients:
                raise UserError('No selected, unassigned pending guests remain for scheduling.')
            if not self.schedule_datetime or self.schedule_recipient_count <= 0:
                raise UserError('Set a valid schedule date/time and a recipient count greater than zero.')
            batch = self.env['whatsapp.automation.batch'].create({
                'name': '%s - %s' % (self.name, fields.Datetime.to_string(self.schedule_datetime)),
                'campaign_id': self.id, 'scheduled_datetime': self.schedule_datetime,
                'state': 'scheduled',
            })
            recipients.write({'batch_id': batch.id})
            if self.state not in ('sending', 'paused'):
                self.write({'state': 'ready'})
            return {
                'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'title': 'Schedule Created', 'message': '%s selected guest(s) scheduled.' % len(recipients), 'type': 'success', 'sticky': False},
            }
        return super().action_create_scheduled_batch()


class WhatsAppRecipientInviziaSelection(models.Model):
    _inherit = 'whatsapp.automation.campaign.recipient'

    invizia_guest_id = fields.Many2one('invizia.crm.guest', string='Master Guest', index=True, ondelete='set null', readonly=True)
    invizia_selected = fields.Boolean(string='Selected for Campaign', default=False, index=True, copy=False)
    invizia_personalization_mode = fields.Selection([
        ('csv', 'Master CSV'), ('manual', 'Manual'),
    ], string='Personalization', default='csv', copy=False)
    invizia_invitation_type = fields.Char(string='Manual Invitation Type', copy=False)
    invizia_invitation_date = fields.Date(string='Manual Invitation Date', copy=False)

    last_attempt_at = fields.Datetime(string='Last Attempt At', readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sync_invizia_guest()
        return records

    def write(self, vals):
        vals = dict(vals)
        if vals.get('batch_id'):
            for recipient in self:
                campaign = recipient.campaign_id
                if campaign.invizia_event_id and not (vals.get('invizia_selected', recipient.invizia_selected)):
                    raise ValidationError('Only guests selected for this Event campaign can be assigned to a sending batch.')
        if vals.get('status') in ('sent', 'failed') and 'last_attempt_at' not in vals:
            vals['last_attempt_at'] = fields.Datetime.now()
        result = super().write(vals)
        if {'campaign_id', 'phone', 'name'} & set(vals):
            self._sync_invizia_guest()
        if {'invizia_invitation_type', 'invizia_invitation_date'} & set(vals):
            for recipient in self.filtered(lambda r: r.invizia_personalization_mode == 'manual'):
                try:
                    data = json.loads(recipient.dynamic_data or '{}')
                    if not isinstance(data, dict):
                        data = {}
                except (TypeError, ValueError):
                    data = {}
                data['invitation_type'] = recipient.invizia_invitation_type or ''
                data['invitation_date'] = fields.Date.to_string(recipient.invizia_invitation_date) if recipient.invizia_invitation_date else ''
                recipient.write({'dynamic_data': json.dumps(data, ensure_ascii=False)})
        return result

    def _sync_invizia_guest(self):
        Guest = self.env['invizia.crm.guest']
        for recipient in self:
            campaign = recipient.campaign_id
            if not campaign.partner_id or not recipient.phone:
                continue
            normalized = Guest.normalize_phone(recipient.phone)
            if not normalized:
                continue
            guest = Guest.search([
                ('partner_id', '=', campaign.partner_id.id),
                ('phone_normalized', '=', normalized),
            ], limit=1)
            if not guest:
                guest = Guest.create({
                    'name': recipient.name or recipient.phone,
                    'partner_id': campaign.partner_id.id,
                    'phone': recipient.phone,
                })
            if campaign.invizia_event_id and guest.partner_id == campaign.partner_id:
                guest.write({'event_ids': [(4, campaign.invizia_event_id.id)]})
            if recipient.invizia_guest_id != guest:
                recipient.with_context(skip_invizia_guest_sync=True).write({'invizia_guest_id': guest.id})

    @api.model
    def action_sync_invizia_crm_guests(self):
        self.search([])._sync_invizia_guest()
        return True
