from odoo import models, fields


class WhatsAppMessage(models.Model):
    _name = 'whatsapp.automation.message'
    _description = 'WhatsApp Message History'
    _order = 'create_date desc'

    campaign_id = fields.Many2one(
        'whatsapp.automation.campaign',
        string='Campaign'
    )

    recipient_id = fields.Many2one(
        'whatsapp.automation.campaign.recipient',
        string='Recipient'
    )

    batch_id = fields.Many2one(
        'whatsapp.automation.batch',
        string='Sending Batch',
        ondelete='set null',
    )

    attempt_number = fields.Integer(
        string='Attempt Number',
        default=1,
        readonly=True,
    )

    account_id = fields.Many2one(
        'whatsapp.automation.account',
        string='WhatsApp Account'
    )

    phone = fields.Char(
        string='Phone Number'
    )

    message = fields.Text(
        string='Message'
    )

    attachment_id = fields.Many2one(
        'ir.attachment',
        string='Attachment'
    )

    attachment_filename = fields.Char(
        string='Sent Attachment Filename',
        readonly=True,
    )

    use_name_in_message = fields.Boolean(
        string='Name Used in Message',
        readonly=True,
    )

    use_name_in_pdf = fields.Boolean(
        string='Name Used in PDF',
        readonly=True,
    )

    use_name_as_filename = fields.Boolean(
        string='Name Used in PDF Filename',
        readonly=True,
    )

    status = fields.Selection(
        [
            ('sent', 'Sent'),
            ('failed', 'Failed'),
        ],
        string='Status',
        required=True
    )

    sent_at = fields.Datetime(
        string='Sent At'
    )

    error_message = fields.Text(
        string='Error'
    )