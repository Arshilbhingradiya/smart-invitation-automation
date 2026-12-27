from odoo import fields, models
from odoo.exceptions import UserError


class WhatsAppCampaignBatchWizard(models.TransientModel):
    _name = 'whatsapp.automation.batch.wizard'
    _description = 'Create a Manual WhatsApp Sending Batch'

    name = fields.Char(string='Batch Name', required=True)
    campaign_id = fields.Many2one(
        'whatsapp.automation.campaign',
        string='Campaign',
        required=True,
        readonly=True,
    )
    scheduled_datetime = fields.Datetime(
        string='Scheduled Date & Time',
        required=True,
        default=fields.Datetime.now,
    )
    whatsapp_account_id = fields.Many2one(
        'whatsapp.automation.account',
        string='WhatsApp Account',
        help='Leave empty to use the campaign WhatsApp account.',
    )
    recipient_ids = fields.Many2many(
        'whatsapp.automation.campaign.recipient',
        'whatsapp_batch_wizard_recipient_rel',
        'wizard_id',
        'recipient_id',
        string='Select Guests',
        domain="[('campaign_id', '=', campaign_id), ('batch_id', '=', False), ('status', '=', 'pending')]",
        required=True,
    )

    def action_create_batch(self):
        self.ensure_one()
        if not self.recipient_ids:
            raise UserError('Select at least one unassigned pending guest.')
        invalid = self.recipient_ids.filtered(
            lambda recipient:
                recipient.campaign_id != self.campaign_id
                or recipient.batch_id
                or recipient.status != 'pending'
        )
        if invalid:
            raise UserError(
                'Only pending, unassigned guests from this campaign can be selected. '
                'Please refresh the guest selection and try again.'
            )

        batch = self.env['whatsapp.automation.batch'].create({
            'name': self.name,
            'campaign_id': self.campaign_id.id,
            'scheduled_datetime': self.scheduled_datetime,
            'whatsapp_account_id': self.whatsapp_account_id.id or False,
            'state': 'scheduled',
        })
        self.recipient_ids.write({'batch_id': batch.id})
        if self.campaign_id.state not in ('sending', 'paused'):
            self.campaign_id.write({'state': 'ready'})

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Manual Batch Created',
                'message': '%s guest(s) assigned to %s.' % (
                    len(self.recipient_ids), batch.name
                ),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            },
        }
