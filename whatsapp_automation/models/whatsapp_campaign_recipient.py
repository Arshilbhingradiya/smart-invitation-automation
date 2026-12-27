from odoo import fields, models


class WhatsAppCampaignRecipient(models.Model):
    """
    Store an individual recipient of a WhatsApp campaign.

    Recipient data can be imported from a CSV file. The CSV may contain
    arbitrary additional columns, which are stored in ``dynamic_data`` and
    can later be used as placeholders in messages and PDF templates.

    Personalization controls are intentionally kept as Odoo fields instead
    of CSV columns. This allows the user to decide from the Odoo interface
    whether a recipient's name should be used in the message, PDF, or PDF
    filename.
    """

    _name = 'whatsapp.automation.campaign.recipient'
    _description = 'WhatsApp Campaign Recipient'
    _order = 'id asc'

    campaign_id = fields.Many2one(
        'whatsapp.automation.campaign',
        string='Campaign',
        required=True,
        ondelete='cascade',
        help='Campaign to which this recipient belongs.',
    )

    batch_id = fields.Many2one(
        'whatsapp.automation.batch',
        string='Sending Batch',
        ondelete='set null',
        domain="[('campaign_id', '=', campaign_id)]",
        help='The scheduled sending batch for this recipient.',
    )

    name = fields.Char(
        string='Name',
        help='Recipient name imported from the CSV file.',
    )

    phone = fields.Char(
        string='Phone Number',
        required=True,
        help='Recipient WhatsApp phone number.',
    )

    dynamic_data = fields.Text(
        string='CSV Data',
        help=(
            'Additional data imported from the CSV file. '
            'This data is stored dynamically and can be used '
            'with message and PDF placeholders.'
        ),
    )

    use_name_in_message = fields.Boolean(
        string='Name in Message',
        default=False,
        help=(
            "If enabled, the recipient's name can be used when "
            'processing the WhatsApp message template.'
        ),
    )

    use_name_in_pdf = fields.Boolean(
        string='Name in PDF',
        default=False,
        help=(
            "If enabled, the recipient's name can be inserted "
            'into the personalized PDF.'
        ),
    )

    use_name_as_filename = fields.Boolean(
        string='Name as PDF Filename',
        default=False,
        help=(
            "If enabled, the recipient's name is used as the "
            'filename of the generated PDF.'
        ),
    )

    personalized_message = fields.Text(
        string='Personalized Message',
        readonly=True,
        help=(
            'Final message generated for this recipient after '
            'placeholders have been replaced.'
        ),
    )

    status = fields.Selection(
        [
            ('pending', 'Pending'), 
            ('sending', 'Sending'),
            ('sent', 'Sent'),
            ('failed', 'Failed'),
        ],
        string='Status',
        default='pending',
        required=True,
        help='Current delivery status for this recipient.',
    )

    sent_attachment_filename = fields.Char(
        string='Sent PDF Filename',
        readonly=True,
        help='The exact attachment filename used for the latest send attempt.',
    )

    sent_at = fields.Datetime(
        string='Sent At',
        readonly=True,
        help='Date and time when the message was successfully sent.',
    )

    error_message = fields.Text(
        string='Error',
        readonly=True,
        help='Error details when message delivery fails.',
    )