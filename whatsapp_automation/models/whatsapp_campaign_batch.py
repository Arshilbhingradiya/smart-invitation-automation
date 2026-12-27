from odoo import api, fields, models
from odoo.exceptions import UserError


class WhatsAppCampaignBatch(models.Model):
    _name = 'whatsapp.automation.batch'
    _description = 'WhatsApp Campaign Sending Batch'
    _order = 'scheduled_datetime, id'

    name = fields.Char(string='Batch Name', required=True)
    campaign_id = fields.Many2one(
        'whatsapp.automation.campaign',
        string='Campaign',
        required=True,
        ondelete='cascade',
    )
    scheduled_datetime = fields.Datetime(
        string='Scheduled Date & Time',
        required=True,
        default=fields.Datetime.now,
        index=True,
        help='The batch starts automatically when this local date/time is reached and the WhatsApp account is connected.',
    )
    whatsapp_account_id = fields.Many2one(
        'whatsapp.automation.account',
        string='WhatsApp Account',
        help='Optional account override. If empty, the campaign account is used.',
    )
    recipient_ids = fields.One2many(
        'whatsapp.automation.campaign.recipient',
        'batch_id',
        string='Guests',
    )
    message_ids = fields.One2many(
        'whatsapp.automation.message',
        'batch_id',
        string='Message History',
    )
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('scheduled', 'Scheduled'),
            ('sending', 'Sending'),
            ('done', 'Completed'),
            ('failed', 'Completed with Failures'),
            ('paused', 'Paused'),
        ],
        string='Status',
        default='draft',
        required=True,
        readonly=True,
    )
    total_count = fields.Integer(string='Total Guests', compute='_compute_counts')
    sent_count = fields.Integer(string='Sent', compute='_compute_counts')
    failed_count = fields.Integer(string='Failed', compute='_compute_counts')
    pending_count = fields.Integer(string='Pending', compute='_compute_counts')
    sending_count = fields.Integer(string='Sending', compute='_compute_counts')
    started_at = fields.Datetime(string='Started At', readonly=True)
    completed_at = fields.Datetime(string='Completed At', readonly=True)

    @api.depends('recipient_ids', 'recipient_ids.status')
    def _compute_counts(self):
        for batch in self:
            guests = batch.recipient_ids
            batch.total_count = len(guests)
            batch.sent_count = len(guests.filtered(lambda r: r.status == 'sent'))
            batch.failed_count = len(guests.filtered(lambda r: r.status == 'failed'))
            batch.pending_count = len(guests.filtered(lambda r: r.status == 'pending'))
            batch.sending_count = len(guests.filtered(lambda r: r.status == 'sending'))

    def action_delete_batch(self):
        """Delete only an untouched batch; keep all attempted-send history intact."""
        self.ensure_one()
        if self.state in ('sending', 'paused'):
            raise UserError('A sending or paused batch cannot be deleted.')
        if self.message_ids:
            raise UserError(
                'This batch has message attempt history. It cannot be deleted because '
                'the sending audit must be preserved. You can keep it in the dashboard.'
            )
        if self.recipient_ids.filtered(lambda recipient: recipient.status in ('sent', 'sending')):
            raise UserError('A batch containing sent or currently sending guests cannot be deleted.')
        campaign = self.campaign_id
        self.unlink()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Batch Deleted',
                'message': 'The batch was deleted. Its unsent guests are available for another batch.',
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            },
        }

    def action_schedule(self):
        for batch in self:
            eligible = batch.recipient_ids.filtered('invizia_selected') if batch.campaign_id.invizia_event_id else batch.recipient_ids
            if not eligible:
                raise UserError('This schedule has no selected Event campaign guests.')
            batch.write({'state': 'scheduled'})
        return True

    def action_send_now(self):
        for batch in self:
            eligible = batch.recipient_ids.filtered('invizia_selected') if batch.campaign_id.invizia_event_id else batch.recipient_ids
            if not eligible:
                raise UserError('Assign selected Event campaign guests to this batch first.')
            batch.write({'scheduled_datetime': fields.Datetime.now(), 'state': 'scheduled'})
        return True

    def _queue_existing_batch(self):
        """Queue this exact batch; never create or reassign a batch here."""
        self.ensure_one()
        campaign = self.campaign_id

        if campaign.state == 'sending' and campaign.active_batch_id != self:
            raise UserError('This campaign is already sending another batch.')

        account = self.whatsapp_account_id or campaign.whatsapp_account_id
        if not account or account.status != 'connected':
            raise UserError('The WhatsApp account assigned to this batch is not connected.')

        eligible = self.recipient_ids.filtered(
            lambda r: not campaign.invizia_event_id or r.invizia_selected
        )
        pending = eligible.filtered(lambda r: r.status == 'pending')
        if not pending:
            raise UserError('This batch has no pending guests to send.')

        self.write({
            'state': 'sending',
            'started_at': self.started_at or fields.Datetime.now(),
            'completed_at': False,
        })
        campaign.write({'active_batch_id': self.id, 'state': 'sending'})
        self.env.cr.commit()

        try:
            self.env.ref('whatsapp_automation.ir_cron_whatsapp_campaign_queue')._trigger()
        except Exception as error:
            self.write({'state': 'failed'})
            campaign.write({'state': 'ready', 'active_batch_id': False})
            self.env.cr.commit()
            raise UserError('Could not start this batch: %s' % error) from error
        return True

    def _start_batch(self):
        """Start a scheduled/draft batch using pending recipients only."""
        self.ensure_one()
        if self.state == 'paused':
            raise UserError('This batch is paused. Use Resume Sending instead.')
        return self._queue_existing_batch()

    def action_stop_batch(self):
        self.ensure_one()
        if self.state != 'sending':
            raise UserError('Only a running batch can be stopped.')
        return self.campaign_id.action_pause_campaign()

    def action_resume_batch(self):
        self.ensure_one()
        campaign = self.campaign_id
        if self.state != 'paused' or campaign.active_batch_id != self:
            raise UserError('This is not the currently paused batch.')
        if campaign.state != 'paused':
            raise UserError('The campaign must be paused before this batch can resume.')
        # Resume the same batch; sent and failed recipients are not reset.
        return self._queue_existing_batch()

    def action_retry_failed(self):
        self.ensure_one()
        campaign = self.campaign_id
        if campaign.state == 'sending':
            raise UserError('Stop the active sending process before retrying failed guests.')
        eligible = self.recipient_ids.filtered(
            lambda r: r.status == 'failed' and (not campaign.invizia_event_id or r.invizia_selected)
        )
        if not eligible:
            raise UserError('This batch has no failed guests to retry.')
        # Retry only failed recipients in this batch. Preserve attempt/message history.
        eligible.write({'status': 'pending', 'error_message': False, 'sent_at': False})
        campaign.write({'active_batch_id': self.id, 'state': 'ready'})
        return self._queue_existing_batch()

