# import base64
# import csv
# import io
# import json
# import os
# import re
# import tempfile
# import time

# import requests

# from odoo import fields, models
# from odoo.exceptions import UserError


# class WhatsAppCampaign(models.Model):
#     """
#     Manage WhatsApp campaigns and their recipients.

#     A campaign contains:

#     - A WhatsApp account used for sending.
#     - A message template.
#     - An optional common attachment.
#     - A CSV file containing recipient information.
#     - Recipient-specific personalization settings.

#     CSV files must contain ``Name`` and ``Phone``/``Mobile`` as the first
#     two columns. Any additional CSV columns are stored dynamically in
#     ``dynamic_data`` and can be referenced from message templates using
#     placeholders such as::

#         {{name}}
#         {{phone}}
#         {{event_date}}
#         {{venue}}
#         {{table_no}}

#     The three personalization switches are intentionally NOT imported
#     from the CSV. They are controlled from Odoo for each recipient:

#     - ``use_name_in_message``
#     - ``use_name_in_pdf``
#     - ``use_name_as_filename``
#     """

#     _name = 'whatsapp.automation.campaign'
#     _description = 'WhatsApp Campaign'
#     _order = 'create_date desc'

#     name = fields.Char(
#         string='Campaign Name',
#         required=True,
#         help='Name used to identify this WhatsApp campaign.',
#     )

#     partner_id = fields.Many2one(
#         'res.partner',
#         string='Customer',
#         required=True,
#         help='Customer who owns this campaign.',
#     )

#     whatsapp_account_id = fields.Many2one(
#         'whatsapp.automation.account',
#         string='WhatsApp Account',
#         required=True,
#         help='WhatsApp account used to send the campaign.',
#     )

#     message_template = fields.Text(
#         string='Message Template',
#         help=(
#             'Message template sent to recipients. '
#             'Use placeholders such as {{name}}, {{phone}}, '
#             '{{event_date}}, or any additional CSV column.'
#         ),
#     )

#     csv_file = fields.Binary(
#         string='CSV File',
#         help='CSV file containing campaign recipients.',
#     )

#     csv_filename = fields.Char(
#         string='CSV Filename',
#         help='Original filename of the uploaded CSV file.',
#     )

#     attachment_id = fields.Many2one(
#         'ir.attachment',
#         string='Common Attachment',
#         help='Optional attachment sent with campaign messages.',
#     )

#     delay_seconds = fields.Integer(
#         string='Delay Between Messages',
#         default=3,
#         required=True,
#         help='Number of seconds to wait between consecutive messages.',
#     )

#     state = fields.Selection(
#         [
#             ('draft', 'Draft'),
#             ('ready', 'Ready'),
#             ('sending', 'Sending'),
#             ('done', 'Done'),
#             ('failed', 'Failed'),
#         ],
#         string='Status',
#         default='draft',
#         required=True,
#         help='Current state of the campaign.',
#     )

#     total_recipients = fields.Integer(
#         string='Total Recipients',
#         compute='_compute_counts',
#         help='Total number of recipients in the campaign.',
#     )

#     sent_count = fields.Integer(
#         string='Sent',
#         compute='_compute_counts',
#         help='Number of recipients whose messages were sent successfully.',
#     )

#     failed_count = fields.Integer(
#         string='Failed',
#         compute='_compute_counts',
#         help='Number of recipients whose messages failed.',
#     )

#     pending_count = fields.Integer(
#         string='Pending',
#         compute='_compute_counts',
#         help='Number of recipients waiting to be processed.',
#     )

#     recipient_ids = fields.One2many(
#         'whatsapp.automation.campaign.recipient',
#         'campaign_id',
#         string='Recipients',
#         help='Recipients belonging to this campaign.',
#     )

#     def _compute_counts(self):
#         """
#         Calculate recipient statistics for each campaign.

#         The counters are calculated directly from recipient statuses so
#         that the campaign always reflects the current state of its
#         recipients.
#         """
#         for campaign in self:
#             recipients = campaign.recipient_ids

#             campaign.total_recipients = len(recipients)

#             campaign.sent_count = len(
#                 recipients.filtered(
#                     lambda recipient: recipient.status == 'sent'
#                 )
#             )

#             campaign.failed_count = len(
#                 recipients.filtered(
#                     lambda recipient: recipient.status == 'failed'
#                 )
#             )

#             campaign.pending_count = len(
#                 recipients.filtered(
#                     lambda recipient: recipient.status == 'pending'
#                 )
#             )

#     def action_import_csv(self):
#         """
#         Import campaign recipients from the uploaded CSV file.

#         CSV structure:

#             Name,Phone,Event Date,Venue
#             Rahul Patel,9876543210,15 Oct 2026,Surat

#         The first column must be ``Name`` and the second column must be
#         a supported phone column such as ``Phone`` or ``Mobile No``.

#         Every column after the first two columns is stored in
#         ``recipient.dynamic_data``. This allows arbitrary CSV fields to
#         later be used as message or PDF placeholders.

#         Existing recipients of this campaign are removed before the new
#         CSV data is imported.

#         Returns:
#             bool: True when the import succeeds.
#         """
#         self.ensure_one()

#         if not self.csv_file:
#             raise UserError(
#                 'Please upload a CSV file first.'
#             )

#         try:
#             decoded_file = base64.b64decode(
#                 self.csv_file
#             )

#             csv_content = decoded_file.decode(
#                 'utf-8-sig'
#             )

#             reader = csv.DictReader(
#                 io.StringIO(csv_content)
#             )

#             if not reader.fieldnames:
#                 raise UserError(
#                     'CSV file does not contain headers.'
#                 )

#             # Clean header names while preserving the original
#             # spelling/capitalization supplied by the customer.
#             headers = [
#                 (header or '').strip()
#                 for header in reader.fieldnames
#             ]

#             if len(headers) < 2:
#                 raise UserError(
#                     'CSV must contain at least Name and Phone columns.'
#                 )

#             name_header = headers[0]
#             phone_header = headers[1]

#             # The first column is intentionally fixed because every
#             # recipient needs a name field in Odoo.
#             if name_header.lower() != 'name':
#                 raise UserError(
#                     'First column must be "Name".'
#                 )

#             # Support common names for the phone column.
#             supported_phone_headers = [
#                 'phone',
#                 'phone no',
#                 'mobile',
#                 'mobile no',
#                 'mobile number',
#                 'phone number',
#             ]

#             if phone_header.lower() not in supported_phone_headers:
#                 raise UserError(
#                     'Second column must be "Phone", '
#                     '"Mobile", or "Mobile No".'
#                 )

#             # Remove existing recipients so importing a new CSV gives
#             # the campaign a clean recipient list.
#             self.recipient_ids.unlink()

#             Recipient = self.env[
#                 'whatsapp.automation.campaign.recipient'
#             ]

#             created_count = 0

#             for row in reader:
#                 name = (
#                     row.get(name_header) or ''
#                 ).strip()

#                 phone = (
#                     row.get(phone_header) or ''
#                 ).strip()

#                 # A recipient without a phone number cannot be sent
#                 # through WhatsApp, so skip that row.
#                 if not phone:
#                     continue

#                 # Store every CSV column after Name and Phone.
#                 #
#                 # Example:
#                 #
#                 # CSV:
#                 # Name,Phone,Venue,Table
#                 #
#                 # dynamic_data:
#                 # {
#                 #     "Venue": "Surat",
#                 #     "Table": "12"
#                 # }
#                 dynamic_data = {}

#                 for header in headers[2:]:
#                     value = (
#                         row.get(header) or ''
#                     ).strip()

#                     dynamic_data[header] = value

#                 Recipient.create({
#                     'campaign_id': self.id,
#                     'name': name,
#                     'phone': phone,
#                     'dynamic_data': json.dumps(
#                         dynamic_data,
#                         ensure_ascii=False,
#                     ),
#                     'status': 'pending',
#                 })

#                 created_count += 1

#             if created_count == 0:
#                 raise UserError(
#                     'No valid recipients were found in the CSV.'
#                 )

#             self.write({
#                 'state': 'ready',
#             })

#             return True

#         except UnicodeDecodeError as error:
#             raise UserError(
#                 'Could not read the CSV file. '
#                 'Please save it as UTF-8 CSV.'
#             ) from error

#         except csv.Error as error:
#             raise UserError(
#                 f'Invalid CSV file:\n\n{error}'
#             ) from error

#     def _get_recipient_dynamic_data(self, recipient):
#         """
#         Read dynamic CSV data stored on a recipient.

#         Args:
#             recipient: A ``whatsapp.automation.campaign.recipient``
#                 record.

#         Returns:
#             dict: Parsed dynamic CSV data. An empty dictionary is
#             returned when no valid dynamic data exists.
#         """
#         try:
#             data = json.loads(
#                 recipient.dynamic_data or '{}'
#             )

#             if isinstance(data, dict):
#                 return data

#         except (TypeError, json.JSONDecodeError):
#             pass

#         return {}

#     def _replace_placeholder(self, template, key, value):
#         """
#         Replace a placeholder in both supported formatting styles.

#         Supported forms:

#             {{name}}
#             {{ name }}

#         Args:
#             template: Original template string.
#             key: Placeholder key.
#             value: Value to insert.

#         Returns:
#             str: Template after replacement.
#         """
#         value = '' if value is None else str(value)

#         template = template.replace(
#             '{{' + key + '}}',
#             value,
#         )

#         template = template.replace(
#             '{{ ' + key + ' }}',
#             value,
#         )

#         return template

#     def _prepare_message(self, recipient):
#         """
#         Generate the final WhatsApp message for one recipient.

#         The message supports:

#         - ``{{name}}``
#         - ``{{phone}}``
#         - Any additional CSV column.

#         The recipient's name is only inserted when
#         ``use_name_in_message`` is enabled.

#         This allows one campaign to contain both personalized and
#         non-personalized recipients.

#         Example template:

#             Hello {{name}},

#             Your event is on {{event_date}} at {{venue}}.

#         If ``use_name_in_message`` is disabled, ``{{name}}`` becomes
#         an empty string while other placeholders continue to work.

#         Args:
#             recipient: Campaign recipient record.

#         Returns:
#             str: Final personalized message.
#         """
#         template = self.message_template or ''

#         dynamic_data = self._get_recipient_dynamic_data(
#             recipient
#         )

#         # Name is deliberately controlled by the Odoo Boolean field.
#         #
#         # This is NOT controlled by a CSV column.
#         name_value = (
#             recipient.name or ''
#             if recipient.use_name_in_message
#             else ''
#         )

#         basic_values = {
#             'name': name_value,
#             'phone': recipient.phone or '',
#         }

#         message = template

#         # Replace standard recipient placeholders.
#         for key, value in basic_values.items():
#             message = self._replace_placeholder(
#                 message,
#                 key,
#                 value,
#             )

#         # Replace arbitrary CSV columns.
#         #
#         # Example:
#         # {{event_date}} -> 15 Oct 2026
#         # {{venue}} -> Surat
#         # {{table_no}} -> 12
#         for key, value in dynamic_data.items():
#             message = self._replace_placeholder(
#                 message,
#                 key,
#                 value,
#             )

#         return message

#     def _create_attachment_file(self, attachment):
#         """
#         Create a temporary file from an Odoo attachment.

#         The original attachment filename and extension are preserved.

#         Args:
#             attachment: ``ir.attachment`` record.

#         Returns:
#             str: Absolute path of the temporary file.

#         Raises:
#             UserError: If the attachment cannot be written to disk.
#         """
#         temp_dir = tempfile.gettempdir()

#         original_filename = (
#             attachment.name or 'attachment'
#         )

#         # Keep only the filename and remove any possible directory
#         # component.
#         original_filename = os.path.basename(
#             original_filename
#         )

#         # Replace characters that are invalid on Windows.
#         invalid_chars = '<>:"/\\|?*'

#         for char in invalid_chars:
#             original_filename = original_filename.replace(
#                 char,
#                 '_',
#             )

#         if not original_filename:
#             original_filename = 'attachment'

#         attachment_path = os.path.join(
#             temp_dir,
#             (
#                 f'odoo_whatsapp_'
#                 f'{attachment.id}_'
#                 f'{original_filename}'
#             ),
#         )

#         try:
#             file_data = base64.b64decode(
#                 attachment.datas
#             )

#             with open(
#                 attachment_path,
#                 'wb',
#             ) as file:
#                 file.write(file_data)

#         except Exception as error:
#             raise UserError(
#                 'Could not create temporary attachment file:\n\n'
#                 f'{error}'
#             ) from error

#         return attachment_path

#     def _get_attachment_filename(self, recipient):
#         """
#         Determine the filename sent to WhatsApp for a recipient.

#         When ``use_name_as_filename`` is enabled, the recipient name
#         becomes the filename.

#         Otherwise the original attachment filename is used.

#         Examples:

#             Rahul Patel.pdf
#             invitation.pdf

#         Args:
#             recipient: Campaign recipient record.

#         Returns:
#             str or bool: Filename to send, or False when no attachment
#             exists.
#         """
#         if not self.attachment_id:
#             return False

#         original_filename = (
#             self.attachment_id.name or 'attachment'
#         )

#         original_filename = os.path.basename(
#             original_filename
#         )

#         if not recipient.use_name_as_filename:
#             return original_filename

#         recipient_name = (
#             recipient.name or 'recipient'
#         )

#         safe_name = re.sub(
#             r'[<>:"/\\|?*]',
#             '_',
#             recipient_name,
#         ).strip()

#         if not safe_name:
#             safe_name = 'recipient'

#         attachment_extension = os.path.splitext(
#             original_filename
#         )[1]

#         return (
#             f'{safe_name}'
#             f'{attachment_extension}'
#         )

#     def action_send_campaign(self):
#         """
#         Send the campaign to all pending recipients.

#         The method:

#         1. Validates the WhatsApp account.
#         2. Validates recipients and campaign content.
#         3. Creates a temporary attachment if required.
#         4. Generates each recipient's personalized message.
#         5. Generates the appropriate attachment filename.
#         6. Sends the data to the Node.js WhatsApp Worker.
#         7. Stores success/failure information in Odoo.
#         8. Updates the final campaign status.
#         9. Removes the temporary attachment.

#         PDF content personalization itself will be added in the next
#         development step. The ``use_name_in_pdf`` Boolean is already
#         part of the recipient model and will control that functionality.

#         Returns:
#             bool: True after campaign processing completes.
#         """
#         self.ensure_one()

#         # ================================================================
#         # VALIDATION
#         # ================================================================

#         if not self.whatsapp_account_id:
#             raise UserError(
#                 'Please select a WhatsApp Account.'
#             )

#         account = self.whatsapp_account_id

#         if account.status != 'connected':
#             raise UserError(
#                 'The selected WhatsApp Account is not connected.'
#             )

#         if not self.recipient_ids:
#             raise UserError(
#                 'Please import recipients first.'
#             )

#         if (
#             not self.message_template
#             and not self.attachment_id
#         ):
#             raise UserError(
#                 'Please enter a message or select an attachment.'
#             )

#         self.write({
#             'state': 'sending',
#         })

#         WorkerMessage = self.env[
#             'whatsapp.automation.message'
#         ]

#         # ================================================================
#         # CREATE TEMPORARY ATTACHMENT
#         # ================================================================

#         attachment_path = False

#         if self.attachment_id:
#             attachment_path = (
#                 self._create_attachment_file(
#                     self.attachment_id
#                 )
#             )

#         # ================================================================
#         # GET PENDING RECIPIENTS
#         # ================================================================

#         recipients = self.recipient_ids.filtered(
#             lambda recipient: recipient.status == 'pending'
#         )

#         # ================================================================
#         # SEND MESSAGES
#         # ================================================================

#         for index, recipient in enumerate(
#             recipients
#         ):
#             message = self._prepare_message(
#                 recipient
#             )

#             # Save the exact generated message for history/debugging.
#             recipient.write({
#                 'personalized_message': message,
#             })

#             attachment_filename = (
#                 self._get_attachment_filename(
#                     recipient
#                 )
#             )

#             try:
#                 response = requests.post(
#                     (
#                         f'{account.worker_url}'
#                         '/messages/send'
#                     ),
#                     json={
#                         'accountId': str(account.id),
#                         'phone': recipient.phone,
#                         'message': message,
#                         'attachmentPath': attachment_path,
#                         'attachmentFilename': (
#                             attachment_filename
#                         ),
#                     },
#                     timeout=120,
#                 )

#                 if response.status_code != 200:
#                     raise Exception(
#                         'WhatsApp Worker returned '
#                         f'HTTP {response.status_code}: '
#                         f'{response.text}'
#                     )

#                 data = response.json()

#                 if not data.get('success'):
#                     raise Exception(
#                         data.get(
#                             'error',
#                             'WhatsApp Worker failed.',
#                         )
#                     )

#                 # ========================================================
#                 # MESSAGE SENT
#                 # ========================================================

#                 sent_time = fields.Datetime.now()

#                 recipient.write({
#                     'status': 'sent',
#                     'sent_at': sent_time,
#                     'error_message': False,
#                 })

#                 WorkerMessage.create({
#                     'campaign_id': self.id,
#                     'recipient_id': recipient.id,
#                     'account_id': account.id,
#                     'phone': recipient.phone,
#                     'message': message,
#                     'attachment_id': (
#                         self.attachment_id.id
#                         if self.attachment_id
#                         else False
#                     ),
#                     'status': 'sent',
#                     'sent_at': sent_time,
#                 })

#                 # ========================================================
#                 # DELAY
#                 # ========================================================

#                 if index < len(recipients) - 1:
#                     time.sleep(
#                         max(
#                             self.delay_seconds,
#                             0,
#                         )
#                     )

#             except Exception as error:
#                 error_text = str(error)

#                 recipient.write({
#                     'status': 'failed',
#                     'error_message': error_text,
#                 })

#                 WorkerMessage.create({
#                     'campaign_id': self.id,
#                     'recipient_id': recipient.id,
#                     'account_id': account.id,
#                     'phone': recipient.phone,
#                     'message': message,
#                     'attachment_id': (
#                         self.attachment_id.id
#                         if self.attachment_id
#                         else False
#                     ),
#                     'status': 'failed',
#                     'error_message': error_text,
#                 })

#         # ================================================================
#         # FINAL CAMPAIGN STATUS
#         # ================================================================

#         pending = self.recipient_ids.filtered(
#             lambda recipient: recipient.status == 'pending'
#         )

#         failed = self.recipient_ids.filtered(
#             lambda recipient: recipient.status == 'failed'
#         )

#         if pending or failed:
#             self.write({
#                 'state': 'failed',
#             })
#         else:
#             self.write({
#                 'state': 'done',
#             })

#         # ================================================================
#         # CLEAN TEMPORARY ATTACHMENT
#         # ================================================================

#         if attachment_path:
#             try:
#                 if os.path.exists(
#                     attachment_path
#                 ):
#                     os.remove(
#                         attachment_path
#                     )
#             except OSError:
#                 # The temporary file is not critical after the
#                 # campaign has finished. Do not fail the campaign
#                 # because cleanup could not be completed.
#                 pass

#         return True
"""
WhatsApp Campaign model.

This model handles:

- CSV recipient import
- Dynamic CSV data
- WhatsApp message placeholders
- Common attachments
- Optional recipient-specific PDF personalization
- WhatsApp Worker communication
- Message history
"""

import base64
import csv
import io
import json
import os
import re
import tempfile
import time
import logging
import requests
import threading
_logger = logging.getLogger(__name__)
from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import UserError
from odoo.modules.registry import Registry

# Only ONE runner (thread or cron) may process a campaign at a time.
CAMPAIGN_LOCK_KEY = 7731

from ..utils.pdf_personalizer import (
    create_recipient_pdf,
    sanitize_filename,
)


class WhatsAppCampaign(models.Model):
    """
    WhatsApp campaign.

    A campaign contains a common WhatsApp message and optionally
    a common attachment that can be sent to multiple recipients.
    """

    _name = 'whatsapp.automation.campaign'
    _description = 'WhatsApp Campaign'
    _order = 'create_date desc'

    name = fields.Char(
        string='Campaign Name',
        required=True,
    )

    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        required=True,
    )
    sending_count = fields.Integer(
        string='Sending',
        compute='_compute_counts',
    )

    whatsapp_account_id = fields.Many2one(
        'whatsapp.automation.account',
        string='WhatsApp Account',
        required=True,
    )

    batch_ids = fields.One2many(
        'whatsapp.automation.batch',
        'campaign_id',
        string='Sending Batches',
    )

    active_batch_id = fields.Many2one(
        'whatsapp.automation.batch',
        string='Currently Processing Batch',
        copy=False,
        readonly=True,
    )

    schedule_recipient_count = fields.Integer(
        string='Recipients in This Schedule', default=70,
        help='How many pending recipients to automatically assign to the next schedule.',
    )
    schedule_datetime = fields.Datetime(
        string='Send Date & Time', default=fields.Datetime.now,
        help='The selected recipients will be sent automatically at this date and time.',
    )

    message_template = fields.Text(
        string='Message Template',
    )

    csv_file = fields.Binary(
        string='CSV File',
    )

    csv_filename = fields.Char(
        string='CSV Filename',
    )

    attachment_id = fields.Many2one(
        'ir.attachment',
        string='Common Attachment',
    )

    delay_seconds = fields.Integer(
        string='Delay Between Messages',
        default=3,
        required=True,
    )

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('ready', 'Ready'),
            ('sending', 'Sending'),
            ('paused', 'Paused'),
            ('done', 'Done'),
            ('failed', 'Failed'),
        ],
        string='Status',
        default='draft',
        required=True,
    )

    total_recipients = fields.Integer(
        string='Total Recipients',
        compute='_compute_counts',
    )

    sent_count = fields.Integer(
        string='Sent',
        compute='_compute_counts',
    )

    failed_count = fields.Integer(
        string='Failed',
        compute='_compute_counts',
    )

    pending_count = fields.Integer(
        string='Pending',
        compute='_compute_counts',
    )

    today_sent_count = fields.Integer(
        string='Sent Today',
        compute='_compute_daily_dashboard',
    )
    today_failed_count = fields.Integer(
        string='Failed Today',
        compute='_compute_daily_dashboard',
    )
    today_batch_count = fields.Integer(
        string='Batches Today',
        compute='_compute_daily_dashboard',
    )

    progress_percent = fields.Float(
        string='Progress',
        compute='_compute_counts',
    )

    progress_label = fields.Char(
        string='Progress Details',
        compute='_compute_counts',
    )

    recipient_ids = fields.One2many(
        'whatsapp.automation.campaign.recipient',
        'campaign_id',
        string='Recipients',
    )

    message_ids = fields.One2many(
        'whatsapp.automation.message',
        'campaign_id',
        string='Message History',
    )

    @api.depends('recipient_ids.status', 'recipient_ids.invizia_selected', 'invizia_event_id', 'state')
    def _compute_counts(self):
        """Calculate recipient counters, then derive progress from them."""
        for campaign in self:
            recipients = campaign.recipient_ids.filtered('invizia_selected') if campaign.invizia_event_id else campaign.recipient_ids
            campaign.total_recipients = len(recipients)
            campaign.sending_count = len(recipients.filtered(lambda r: r.status == 'sending'))
            campaign.sent_count = len(recipients.filtered(lambda r: r.status == 'sent'))
            campaign.failed_count = len(recipients.filtered(lambda r: r.status == 'failed'))
            campaign.pending_count = len(recipients.filtered(lambda r: r.status == 'pending'))

            completed = campaign.sent_count + campaign.failed_count
            campaign.progress_percent = (
                completed * 100.0 / campaign.total_recipients
                if campaign.total_recipients else 0.0
            )

            if campaign.total_recipients:
                label = f'{campaign.sent_count} / {campaign.total_recipients} sent'
                if campaign.sending_count:
                    label += f' - {campaign.sending_count} sending'
                if campaign.failed_count:
                    label += f' ({campaign.failed_count} failed)'
                if campaign.state == 'sending':
                    label += f' - {campaign.pending_count} pending'
                campaign.progress_label = label
            else:
                campaign.progress_label = 'No recipients'

    @api.depends('message_ids.status', 'message_ids.sent_at', 'message_ids.batch_id', 'batch_ids.scheduled_datetime')
    def _compute_daily_dashboard(self):
        """Compute today's campaign activity using message attempt history."""
        import pytz
        from datetime import datetime, time, timedelta

        today = fields.Date.context_today(self)
        tz_name = self.env.context.get('tz') or self.env.user.tz or 'UTC'
        user_tz = pytz.timezone(tz_name)
        local_start = user_tz.localize(datetime.combine(today, time.min))
        local_end = local_start + timedelta(days=1)
        start_utc = local_start.astimezone(pytz.UTC).replace(tzinfo=None)
        end_utc = local_end.astimezone(pytz.UTC).replace(tzinfo=None)

        for campaign in self:
            messages = self.env['whatsapp.automation.message'].search([
                ('campaign_id', '=', campaign.id),
                ('sent_at', '>=', fields.Datetime.to_string(start_utc)),
                ('sent_at', '<', fields.Datetime.to_string(end_utc)),
            ])
            campaign.today_sent_count = len(messages.filtered(
                lambda message: message.status == 'sent'
            ))
            campaign.today_failed_count = len(messages.filtered(
                lambda message: message.status == 'failed'
            ))
            sent_batch_ids = set(messages.mapped('batch_id').ids)
            scheduled_today = campaign.batch_ids.filtered(
                lambda batch: batch.scheduled_datetime
                and fields.Datetime.context_timestamp(
                    campaign, batch.scheduled_datetime
                ).date() == today
            )
            campaign.today_batch_count = len(
                sent_batch_ids | set(scheduled_today.ids)
            )

    def action_open_manual_batch_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Create Manual Sending Batch',
            'res_model': 'whatsapp.automation.batch.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_campaign_id': self.id,
                'default_name': '%s - Manual Batch' % self.name,
            },
        }

    def action_import_csv(self):
        """
        Import campaign recipients from the uploaded CSV file.

        The first column must be Name.

        The second column must be one of:

        - Mobile No
        - Mobile
        - Phone
        - Phone No

        All remaining columns are stored dynamically and can be
        referenced by message/PDF placeholders.
        """

        self.ensure_one()

        if not self.csv_file:
            raise UserError(
                'Please upload a CSV file first.'
            )

        try:

            decoded_file = base64.b64decode(
                self.csv_file
            )

            csv_content = decoded_file.decode(
                'utf-8-sig'
            )

            reader = csv.DictReader(
                io.StringIO(csv_content)
            )

            if not reader.fieldnames:
                raise UserError(
                    'CSV file does not contain headers.'
                )

            headers = [
                (header or '').strip()
                for header in reader.fieldnames
            ]

            if len(headers) < 2:
                raise UserError(
                    'CSV must contain at least '
                    'Name and Mobile No columns.'
                )

            name_header = headers[0]
            phone_header = headers[1]

            if name_header.lower() != 'name':
                raise UserError(
                    'First column must be "Name".'
                )

            if phone_header.lower() not in [
                'mobile no',
                'mobile',
                'phone',
                'phone no',
            ]:
                raise UserError(
                    'Second column must be "Mobile No".'
                )

            # Append new contacts. Existing recipient records and their delivery
            # statuses are intentionally preserved across repeated CSV imports.
            if self.state == 'sending':
                raise UserError('Pause the campaign before importing more contacts.')

            Recipient = self.env[
                'whatsapp.automation.campaign.recipient'
            ]

            created_count = 0
            skipped_duplicates = 0
            existing_phones = set(
                (phone or '').strip().replace(' ', '').replace('-', '')
                for phone in self.recipient_ids.mapped('phone')
            )

            for row in reader:

                name = (
                    row.get(name_header) or ''
                ).strip()

                phone = (
                    row.get(phone_header) or ''
                ).strip()

                if not phone:
                    continue

                normalized_phone = phone.replace(' ', '').replace('-', '')
                if normalized_phone in existing_phones:
                    skipped_duplicates += 1
                    continue
                existing_phones.add(normalized_phone)

                dynamic_data = {}

                for header in headers[2:]:

                    value = (
                        row.get(header) or ''
                    ).strip()

                    dynamic_data[header] = value

                Recipient.create({
                    'campaign_id': self.id,
                    'name': name,
                    'phone': phone,
                    'dynamic_data': json.dumps(
                        dynamic_data,
                        ensure_ascii=False,
                    ),
                    'status': 'pending',
                })

                created_count += 1

            if created_count == 0:
                raise UserError(
                    'No valid recipients were found in the CSV.'
                )

            if self.state not in ('sending', 'paused'):
                self.write({'state': 'ready'})

            message = '%s new recipient(s) imported.' % created_count
            if skipped_duplicates:
                message += ' %s duplicate phone number(s) skipped.' % skipped_duplicates
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {'title': 'CSV Import', 'message': message, 'type': 'success', 'sticky': False},
            }

        except UnicodeDecodeError:
            raise UserError(
                'Could not read the CSV file. '
                'Please save it as UTF-8 CSV.'
            )

        except csv.Error as error:
            raise UserError(
                f'Invalid CSV file:\n\n{error}'
            )

    # def _prepare_message(self, recipient):
    #     """
    #     Prepare the WhatsApp message for one recipient.

    #     Dynamic CSV columns can be used as placeholders.

    #     Example:

    #         Hello {{name}},
    #         Event: {{Event Date}}
    #         Venue: {{Venue}}
    #     """

    #     template = (
    #         self.message_template or ''
    #     )

    #     try:
    #         dynamic_data = json.loads(
    #             recipient.dynamic_data or '{}'
    #         )
    #     except json.JSONDecodeError:
    #         dynamic_data = {}

    #     message = template

    #     # -----------------------------------------------------
    #     # BASIC PLACEHOLDERS
    #     # -----------------------------------------------------

    #     basic_values = {
    #         'name': recipient.name or '',
    #         'phone': recipient.phone or '',
    #     }

    #     for key, value in basic_values.items():

    #         message = message.replace(
    #             '{{' + key + '}}',
    #             value,
    #         )

    #         message = message.replace(
    #             '{{ ' + key + ' }}',
    #             value,
    #         )

    #     # -----------------------------------------------------
    #     # DYNAMIC CSV PLACEHOLDERS
    #     # -----------------------------------------------------

    #     for key, value in dynamic_data.items():

    #         value = str(value)

    #         message = message.replace(
    #             '{{' + key + '}}',
    #             value,
    #         )

    #         message = message.replace(
    #             '{{ ' + key + ' }}',
    #             value,
    #         )

    #     return message
    
    
    def _prepare_message(self, recipient):
        """
        Prepare the WhatsApp message for one recipient.

        Dynamic CSV columns and manual invitation fields
        can be used as placeholders.
        """

        template = self.message_template or ''

        try:
            dynamic_data = json.loads(
                recipient.dynamic_data or '{}'
            )
        except json.JSONDecodeError:
            dynamic_data = {}

        # Ensure dynamic_data is a dictionary
        if not isinstance(dynamic_data, dict):
            dynamic_data = {}

        message = template

        # -----------------------------------------------------
        # BASIC PLACEHOLDERS
        # -----------------------------------------------------

        basic_values = {
            'name': recipient.name or '',
            'phone': recipient.phone or '',
        }

        for key, value in basic_values.items():
            message = message.replace(
                '{{' + key + '}}', str(value)
            )
            message = message.replace(
                '{{ ' + key + ' }}', str(value)
            )

        # -----------------------------------------------------
        # MANUAL INVITATION PLACEHOLDERS
        # -----------------------------------------------------


        manual_invitation_type = recipient.invizia_invitation_type or ''
        manual_invitation_date = recipient.invizia_invitation_date

        # Use manual values whenever they are assigned.
        # This avoids depending only on the personalization mode flag.
        if manual_invitation_type or manual_invitation_date:

            dynamic_data['invitation_1'] = manual_invitation_type

            dynamic_data['date_1'] = (
                manual_invitation_date.strftime('%d-%m-%Y')
                if manual_invitation_date
                else ''
            )


        # -----------------------------------------------------
        # DYNAMIC CSV / MANUAL PLACEHOLDERS
        # -----------------------------------------------------

        for key, value in dynamic_data.items():

            value = str(value or '')

            message = message.replace(
                '{{' + key + '}}',
                value,
            )

            message = message.replace(
                '{{ ' + key + ' }}',
                value,
            )

        return message


    def _create_attachment_file(self, attachment):
        """
        Create a temporary copy of an Odoo attachment.

        The original attachment remains untouched.

        :param attachment: ir.attachment record.
        :return: Temporary file path.
        """

        temp_dir = tempfile.gettempdir()

        original_filename = (
            attachment.name or 'attachment'
        )

        original_filename = os.path.basename(
            original_filename
        )

        invalid_chars = '<>:"/\\|?*'

        for char in invalid_chars:
            original_filename = (
                original_filename.replace(
                    char,
                    '_',
                )
            )

        if not original_filename:
            original_filename = 'attachment'

        attachment_path = os.path.join(
            temp_dir,
            (
                f'odoo_whatsapp_'
                f'{attachment.id}_'
                f'{original_filename}'
            ),
        )

        try:

            file_data = base64.b64decode(
                attachment.datas
            )

            with open(
                attachment_path,
                'wb',
            ) as file:
                file.write(file_data)

        except Exception as error:
            raise UserError(
                'Could not create temporary attachment file:\n\n'
                f'{error}'
            )

        return attachment_path

    def _prepare_pdf_for_recipient(
        self,
        recipient,
        original_attachment_path,
    ):
        """
        Prepare the PDF that should be sent to one recipient.

        ``use_name_in_pdf`` controls whether personalization is enabled.

        False:
            Original PDF is returned.

        True:
            A new recipient-specific PDF is generated.

        This function does not change the original attachment.
        """

        if not original_attachment_path:
            return False

        if not self.attachment_id:
            return original_attachment_path

        attachment_name = (
            self.attachment_id.name or ''
        )

        if not attachment_name.lower().endswith(
            '.pdf'
        ):
            return original_attachment_path

        return create_recipient_pdf(
            source_pdf_path=original_attachment_path,
            recipient=recipient,
            personalize=bool(
                recipient.use_name_in_pdf
            ),
        )

    def _prepare_attachment_filename(
        self,
        recipient,
    ):
        """
        Determine the filename that WhatsApp should display.

        ``use_name_as_filename`` controls only the filename.

        It is completely independent from PDF personalization.

        Example:

            False -> Wedding Invitation.pdf

            True  -> Rahul Patel.pdf
        """

        if not self.attachment_id:
            return False

        original_filename = (
            self.attachment_id.name
            or 'attachment'
        )

        # -----------------------------------------------------
        # NORMAL / EXISTING BEHAVIOR
        # -----------------------------------------------------

        if not recipient.use_name_as_filename:
            return sanitize_filename(
                original_filename
            )

        # -----------------------------------------------------
        # PERSONALIZED FILENAME
        # -----------------------------------------------------

        recipient_name = (
            recipient.name
            or 'recipient'
        )

        recipient_name = sanitize_filename(
            recipient_name
        )

        extension = os.path.splitext(
            original_filename
        )[1]

        if not extension:
            extension = '.pdf'

        return (
            f'{recipient_name}'
            f'{extension}'
        )
    def get_live_progress(self):
        self.ensure_one()

        return {
            'state': self.state,
            'total_recipients': self.total_recipients,
            'sending_count': self.sending_count,
            'sent_count': self.sent_count,
            'failed_count': self.failed_count,
            'pending_count': self.pending_count,

            'recipients': [
                {
                    'id': recipient.id,
                    'status': recipient.status,
                    'sent_at': recipient.sent_at,
                    'personalized_message':
                        recipient.personalized_message,
                    'error_message':
                        recipient.error_message,
                }
                for recipient in self.recipient_ids
            ],
        }
    # def action_send_campaign(self):
    #     """
    #     Send the campaign to all pending recipients.

    #     Existing message and attachment sending behavior is preserved.

    #     Optional PDF personalization is enabled per recipient using:

    #         use_name_in_pdf

    #     Optional personalized filename is controlled independently using:

    #         use_name_as_filename
    #     """

    #     self.ensure_one()

    #     # =====================================================
    #     # VALIDATION
    #     # =====================================================

    #     if not self.whatsapp_account_id:
    #         raise UserError(
    #             'Please select a WhatsApp Account.'
    #         )

    #     account = (
    #         self.whatsapp_account_id
    #     )

    #     if account.status != 'connected':
    #         raise UserError(
    #             'The selected WhatsApp Account is not connected.'
    #         )

    #     if not self.recipient_ids:
    #         raise UserError(
    #             'Please import recipients first.'
    #         )

    #     if (
    #         not self.message_template
    #         and not self.attachment_id
    #     ):
    #         raise UserError(
    #             'Please enter a message or select an attachment.'
    #         )

    #     self.write({
    #         'state': 'sending',
    #     })

    #     WorkerMessage = self.env[
    #         'whatsapp.automation.message'
    #     ]

    #     # =====================================================
    #     # CREATE COMMON TEMPORARY ATTACHMENT
    #     # =====================================================

    #     attachment_path = False

    #     if self.attachment_id:
    #         attachment_path = (
    #             self._create_attachment_file(
    #                 self.attachment_id
    #             )
    #         )

    #     # =====================================================
    #     # GET PENDING RECIPIENTS
    #     # =====================================================

    #     recipients = (
    #         self.recipient_ids.filtered(
    #             lambda r: r.status == 'pending'
    #         )
    #     )

    #     # =====================================================
    #     # SEND TO EACH RECIPIENT
    #     # =====================================================

    #     for index, recipient in enumerate(
    #         recipients
    #     ):

    #         message = self._prepare_message(
    #             recipient
    #         )

    #         recipient.write({
    #             'personalized_message': message,
    #         })

    #         personalized_attachment_path = (
    #             False
    #         )

    #         attachment_filename = False

    #         try:

    #             # -------------------------------------------------
    #             # PREPARE RECIPIENT PDF
    #             # -------------------------------------------------

    #             if attachment_path:

    #                 personalized_attachment_path = (
    #                     self._prepare_pdf_for_recipient(
    #                         recipient=recipient,
    #                         original_attachment_path=attachment_path,
    #                     )
    #                 )

    #                 # -------------------------------------------------
    #                 # PREPARE FILENAME
    #                 # -------------------------------------------------

    #                 attachment_filename = (
    #                     self._prepare_attachment_filename(
    #                         recipient
    #                     )
    #                 )

    #             # -------------------------------------------------
    #             # SEND THROUGH WHATSAPP WORKER
    #             # -------------------------------------------------

    #             response = requests.post(
    #                 f'{account.worker_url}/messages/send',
    #                 json={
    #                     'accountId': str(
    #                         account.id
    #                     ),
    #                     'phone': recipient.phone,
    #                     'message': message,
    #                     'attachmentPath': (
    #                         personalized_attachment_path
    #                         if personalized_attachment_path
    #                         else None
    #                     ),
    #                     'attachmentFilename': (
    #                         attachment_filename
    #                         if attachment_filename
    #                         else None
    #                     ),
    #                 },
    #                 timeout=120,
    #             )

    #             if response.status_code != 200:
    #                 raise Exception(
    #                     'WhatsApp Worker returned '
    #                     f'HTTP {response.status_code}: '
    #                     f'{response.text}'
    #                 )

    #             data = response.json()

    #             if not data.get('success'):
    #                 raise Exception(
    #                     data.get(
    #                         'error',
    #                         'WhatsApp Worker failed.',
    #                     )
    #                 )

    #             # =================================================
    #             # MESSAGE SENT
    #             # =================================================

    #             sent_time = (
    #                 fields.Datetime.now()
    #             )

    #             recipient.write({
    #                 'status': 'sent',
    #                 'sent_at': sent_time,
    #                 'error_message': False,
    #             })

    #             WorkerMessage.create({
    #                 'campaign_id': self.id,
    #                 'recipient_id': recipient.id,
    #                 'account_id': account.id,
    #                 'phone': recipient.phone,
    #                 'message': message,
    #                 'attachment_id': (
    #                     self.attachment_id.id
    #                     if self.attachment_id
    #                     else False
    #                 ),
    #                 'status': 'sent',
    #                 'sent_at': sent_time,
    #             })

    #             # =================================================
    #             # DELAY
    #             # =================================================

    #             if (
    #                 index
    #                 < len(recipients) - 1
    #             ):
    #                 time.sleep(
    #                     max(
    #                         self.delay_seconds,
    #                         0,
    #                     )
    #                 )

    #         except Exception as error:

    #             error_text = str(
    #                 error
    #             )

    #             recipient.write({
    #                 'status': 'failed',
    #                 'error_message': error_text,
    #             })

    #             WorkerMessage.create({
    #                 'campaign_id': self.id,
    #                 'recipient_id': recipient.id,
    #                 'account_id': account.id,
    #                 'phone': recipient.phone,
    #                 'message': message,
    #                 'attachment_id': (
    #                     self.attachment_id.id
    #                     if self.attachment_id
    #                     else False
    #                 ),
    #                 'status': 'failed',
    #                 'error_message': error_text,
    #             })

    #         finally:

    #             # -------------------------------------------------
    #             # DELETE RECIPIENT-SPECIFIC TEMP PDF
    #             # -------------------------------------------------

    #             if (
    #                 personalized_attachment_path
    #                 and personalized_attachment_path
    #                 != attachment_path
    #             ):
    #                 try:

    #                     if os.path.exists(
    #                         personalized_attachment_path
    #                     ):
    #                         os.remove(
    #                             personalized_attachment_path
    #                         )

    #                 except Exception:
    #                     pass

    #     # =====================================================
    #     # FINAL CAMPAIGN STATUS
    #     # =====================================================

    #     pending = (
    #         self.recipient_ids.filtered(
    #             lambda r: r.status == 'pending'
    #         )
    #     )

    #     failed = (
    #         self.recipient_ids.filtered(
    #             lambda r: r.status == 'failed'
    #         )
    #     )

    #     if pending or failed:
    #         self.write({
    #             'state': 'failed',
    #         })
    #     else:
    #         self.write({
    #             'state': 'done',
    #         })

    #     # =====================================================
    #     # DELETE COMMON TEMP ATTACHMENT
    #     # =====================================================

    #     if attachment_path:

    #         try:

    #             if os.path.exists(
    #                 attachment_path
    #             ):
    #                 os.remove(
    #                     attachment_path
    #                 )

    #         except Exception:
    #             pass

    #     return True


    #     """
    #     Generate a personalized PDF preview for the selected recipient.

    #     The existing PDF personalization logic is reused so that the preview
    #     uses the same personalization behavior as the actual WhatsApp campaign.

    #     The generated PDF is returned as a browser download.
    #     """
    #     self.ensure_one()

    #     if not self.attachment_id:
    #         raise UserError(
    #             'Please upload a PDF attachment before generating a preview.'
    #         )

    #     attachment_name = self.attachment_id.name or ''

    #     if not attachment_name.lower().endswith('.pdf'):
    #         raise UserError(
    #             'Preview is available only for PDF attachments.'
    #         )

    #     if not self.recipient_ids:
    #         raise UserError(
    #             'Please import at least one recipient before generating a preview.'
    #         )

    #     # Use the first recipient for preview.
    #     recipient = self.recipient_ids[0]

    #     attachment_data = base64.b64decode(
    #         self.attachment_id.datas
    #     )

    #     with tempfile.NamedTemporaryFile(
    #         suffix='.pdf',
    #         delete=False
    #     ) as temporary_file:
    #         temporary_file.write(attachment_data)
    #         original_pdf_path = temporary_file.name

    #     preview_pdf_path = False

    #     try:
    #         preview_pdf_path = self._prepare_pdf_for_recipient(
    #             recipient,
    #             original_pdf_path,
    #         )

    #         if not preview_pdf_path:
    #             raise UserError(
    #                 'Could not generate the personalized PDF preview.'
    #             )

    #         with open(
    #             preview_pdf_path,
    #             'rb'
    #         ) as preview_file:
    #             preview_data = base64.b64encode(
    #                 preview_file.read()
    #             )

    #         filename = self._prepare_attachment_filename(
    #             recipient,

    #         )

    #         preview_attachment = self.env[
    #             'ir.attachment'
    #         ].create({
    #             'name': f'Preview - {filename}',
    #             'type': 'binary',
    #             'datas': preview_data,
    #             'res_model': self._name,
    #             'res_id': self.id,
    #             'mimetype': 'application/pdf',
    #         })

    #         return {
    #             'type': 'ir.actions.act_url',
    #             'url': (
    #                 '/web/content/%s?download=true'
    #                 % preview_attachment.id
    #             ),
    #             'target': 'self',
    #         }

    #     finally:
    #         # Remove temporary files created during preview generation.
    #         try:
    #             if original_pdf_path and os.path.exists(
    #                 original_pdf_path
    #             ):
    #                 os.remove(original_pdf_path)
    #         except OSError:
    #             pass

    #         if (
    #             preview_pdf_path
    #             and preview_pdf_path != original_pdf_path
    #             and os.path.exists(preview_pdf_path)
    #         ):
    #             try:
    #                 os.remove(preview_pdf_path)
    #             except OSError:
    #                 pass
    # def action_send_campaign(self):
    #     """
    #     Start WhatsApp campaign sending.

    #     The button does not send WhatsApp messages directly.
    #     It only validates the campaign, marks it as sending,
    #     and triggers the background cron.
    #     """

    #     self.ensure_one()

    #     # ============================================================
    #     # VALIDATION
    #     # ============================================================

    #     if not self.whatsapp_account_id:
    #         raise UserError(
    #             'Please select a WhatsApp Account.'
    #         )

    #     account = self.whatsapp_account_id

    #     if account.status != 'connected':
    #         raise UserError(
    #             'The selected WhatsApp Account is not connected.'
    #         )

    #     if not self.recipient_ids:
    #         raise UserError(
    #             'Please import recipients first.'
    #         )

    #     if (
    #         not self.message_template
    #         and not self.attachment_id
    #     ):
    #         raise UserError(
    #             'Please enter a message or select an attachment.'
    #         )

    #     pending_recipients = self.recipient_ids.filtered(
    #         lambda recipient: recipient.status in (
    #             'pending',
    #             'failed',
    #         )
    #     )

    #     if not pending_recipients:
    #         raise UserError(
    #             'There are no recipients available to send.'
    #         )

    #     # ============================================================
    #     # RESET FAILED RECIPIENTS FOR RETRY
    #     # ============================================================

    #     pending_recipients.filtered(
    #         lambda recipient: recipient.status == 'failed'
    #     ).write({
    #         'status': 'pending',
    #         'error_message': False,
    #         'sent_at': False,
    #     })

    #     # ============================================================
    #     # START CAMPAIGN
    #     # ============================================================

    #     self.write({
    #         'state': 'sending',
    #     })

    #     # Commit immediately so the cron can see the campaign.
    #     self.env.cr.commit()

    #     # ============================================================
    #     # TRIGGER CRON
    #     # ============================================================

    #     try:

    #         cron = self.env.ref(
    #             'whatsapp_automation.ir_cron_whatsapp_campaign_queue'
    #         )

    #         cron._trigger()

    #     except Exception as error:

    #         _logger.exception(
    #             'Failed to trigger WhatsApp campaign cron '
    #             'for campaign %s',
    #             self.id,
    #         )

    #         self.write({
    #             'state': 'failed',
    #         })

    #         self.env.cr.commit()

    #         raise UserError(
    #             'Could not start the WhatsApp campaign:\n\n'
    #             f'{error}'
    #         ) from error

    #     # ============================================================
    #     # RELOAD FORM
    #     # ============================================================

    #     return {
    #         'type': 'ir.actions.client',
    #         'tag': 'reload',
    #     }
    def action_create_scheduled_batch(self):
        """Create a scheduled batch from the next N unassigned pending contacts."""
        self.ensure_one()
        if not self.schedule_datetime or self.schedule_recipient_count <= 0:
            raise UserError('Set a valid schedule date/time and a recipient count greater than zero.')
        if not self.recipient_ids:
            raise UserError('Import a CSV before creating a schedule.')
        recipients = self.env['whatsapp.automation.campaign.recipient'].search([
            ('campaign_id', '=', self.id), ('status', '=', 'pending'), ('batch_id', '=', False)
        ], order='id', limit=self.schedule_recipient_count)
        if not recipients:
            raise UserError('No unassigned pending recipients remain.')
        batch = self.env['whatsapp.automation.batch'].create({
            'name': '%s - %s' % (self.name, fields.Datetime.to_string(self.schedule_datetime)),
            'campaign_id': self.id,
            'scheduled_datetime': self.schedule_datetime,
            'state': 'scheduled',
        })
        recipients.write({'batch_id': batch.id})
        if self.state not in ('sending', 'paused'):
            self.write({'state': 'ready'})
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'title': 'Schedule Created',
                       'message': '%s recipient(s) scheduled for %s.' % (len(recipients), fields.Datetime.to_string(self.schedule_datetime)),
                       'type': 'success', 'sticky': False},
        }

    def action_pause_campaign(self):
        self.ensure_one()
        if self.state != 'sending':
            raise UserError('Only a running campaign can be paused.')
        self.write({'state': 'paused'})
        if self.active_batch_id:
            self.active_batch_id.write({'state': 'paused'})
        self.env.cr.commit()
        return True

    def action_resume_campaign(self):
        self.ensure_one()
        if self.state != 'paused':
            raise UserError('This campaign is not paused.')
        if self.active_batch_id:
            self.active_batch_id.write({'state': 'sending'})
            self.write({'state': 'sending'})
            self.env.cr.commit()
            self.env.ref('whatsapp_automation.ir_cron_whatsapp_campaign_queue')._trigger()
        else:
            self.write({'state': 'ready'})
        return True

    def _cron_process_campaigns(self):
        """
        Process all WhatsApp campaigns currently in sending state.

        The cron is responsible for executing the actual WhatsApp
        worker requests.
        """

        # Start batches whose scheduled date has arrived.
        Batch = self.env['whatsapp.automation.batch']
        due_batches = Batch.search([
            ('state', '=', 'scheduled'),
            ('scheduled_datetime', '<=', fields.Datetime.now()),
        ], order='scheduled_datetime, id')

        for batch in due_batches:
            campaign = batch.campaign_id
            account = batch.whatsapp_account_id or campaign.whatsapp_account_id
            # If WhatsApp is disconnected, keep the schedule pending. The next
            # cron run will retry after the account reconnects.
            if campaign.state in ('sending', 'paused') or campaign.active_batch_id:
                continue
            if not account or account.status != 'connected':
                continue
            batch.write({'state': 'sending', 'started_at': fields.Datetime.now(), 'completed_at': False})
            campaign.write({'active_batch_id': batch.id, 'state': 'sending'})
            self.env.cr.commit()

        campaigns = self.search([
            ('state', '=', 'sending'),
        ])

        if not campaigns:
            return True

        _logger.info(
            'WhatsApp Campaign Queue: found %s campaign(s).',
            len(campaigns),
        )

        for campaign in campaigns:

            try:

                _logger.info(
                    'Starting WhatsApp campaign %s (%s).',
                    campaign.id,
                    campaign.name,
                )

                campaign._process_campaign_in_background()

                _logger.info(
                    'Finished WhatsApp campaign %s (%s).',
                    campaign.id,
                    campaign.name,
                )

            except Exception as error:

                _logger.exception(
                    'WhatsApp campaign %s failed unexpectedly.',
                    campaign.id,
                )

                campaign.write({
                    'state': 'failed',
                })

                self.env.cr.commit()

        return True
    #### naya valal code hai &&&&&&&&&&&&&&&&&&&&&&&&&&&&&&&&&&&&&&&&&&&&&77

    def action_send_campaign(self):
        """
        Start WhatsApp campaign sending.

        The button does NOT send WhatsApp messages directly.

        Flow:
            1. Validate campaign
            2. Send pending recipients only; failed recipients use Retry Failed
            3. Mark campaign as 'sending'
            4. Commit immediately
            5. Trigger the WhatsApp campaign cron
            6. Background process sends recipients one by one
            7. JS polling updates the UI automatically
        """

        self.ensure_one()

        # ============================================================
        # VALIDATION
        # ============================================================

        if self.batch_ids:
            raise UserError(
                'This campaign has sending batches. Please use Schedule Batch '
                'or Send Now on the required batch so only its assigned guests are sent.'
            )

        # Check WhatsApp account
        if not self.whatsapp_account_id:
            raise UserError(
                'Please select a WhatsApp Account.'
            )

        account = self.whatsapp_account_id

        # Check WhatsApp account connection
        if account.status != 'connected':
            raise UserError(
                'The selected WhatsApp Account is not connected.'
            )

        # Check recipients
        eligible_recipients = self._invizia_sendable_recipients() if self.invizia_event_id else self.recipient_ids
        if not eligible_recipients:
            raise UserError(
                'Please select campaign guests from the Event Master Guest List first.' if self.invizia_event_id else 'Please import recipients first.'
            )

        # Check message / attachment
        if (
            not self.message_template
            and not self.attachment_id
        ):
            raise UserError(
                'Please enter a message or select an attachment.'
            )

        # ============================================================
        # GET RECIPIENTS THAT CAN BE SENT
        # ============================================================

        # Start/Resume sends pending recipients only. Failed recipients
        # must be retried explicitly so a normal resume never resends them.
        pending_recipients = eligible_recipients.filtered(
            lambda recipient: recipient.status == 'pending'
        )

        if not pending_recipients:
            raise UserError(
                'There are no recipients available to send.'
            )

        # ============================================================
        # START CAMPAIGN
        # ============================================================

        # IMPORTANT:
        #
        # We DO NOT send WhatsApp messages here.
        #
        # The cron will find campaigns having:
        #
        #     state = 'sending'
        #
        # and will process them in the background.

        self.write({
            'state': 'sending',
        })

        # ============================================================
        # COMMIT IMMEDIATELY
        # ============================================================

        # This is important because the cron runs separately.
        #
        # Without commit:
        # the cron may not see state='sending' yet.

        self.env.cr.commit()

        # ============================================================
        # TRIGGER CAMPAIGN CRON
        # ============================================================

        try:

            cron = self.env.ref(
                'whatsapp_automation.ir_cron_whatsapp_campaign_queue'
            )

            # Trigger the cron immediately.
            #
            # This does NOT mean the cron must wait for the
            # next 1-minute scheduled interval.
            #
            # _trigger() asks Odoo to execute the cron job now.

            cron._trigger()

        except Exception as error:

            _logger.exception(
                'Failed to trigger WhatsApp campaign cron '
                'for campaign %s',
                self.id,
                exc_info=True,
            )

            # If cron could not be triggered,
            # don't leave the campaign stuck in "sending".

            self.write({
                'state': 'failed',
            })

            self.env.cr.commit()

            raise UserError(
                'Could not start the WhatsApp campaign:\n\n'
                f'{error}'
            ) from error

        # ============================================================
        # NO PAGE RELOAD
        # ============================================================

        # IMPORTANT:
        #
        # Do NOT use:
        #
        # return {
        #     'type': 'ir.actions.client',
        #     'tag': 'reload',
        # }
        #
        # because our campaign_progress.js is responsible for
        # refreshing the campaign form automatically.
        #
        # The UI should remain on the same campaign page while:
        #
        #     pending -> sending -> sent/failed
        #
        # changes are happening in the database.

        return True
    def _process_campaign_in_background(self):
        """
        Process all pending recipients for this campaign.

        Each recipient is processed independently.

        Recipient flow:

            pending
                ↓
            sending
                ↓
            sent / failed

        The database is committed after every recipient so the
        Odoo UI can see progress while the campaign is running.
        """

        self.ensure_one()

        active_batch = self.active_batch_id
        account = (
            active_batch.whatsapp_account_id
            if active_batch and active_batch.whatsapp_account_id
            else self.whatsapp_account_id
        )

        # ============================================================
        # VALIDATE ACCOUNT
        # ============================================================

        if not account:
            if active_batch:
                active_batch.write({
                    'state': 'failed',
                    'completed_at': fields.Datetime.now(),
                })
            self.write({
                'state': 'failed',
                'active_batch_id': False,
            })
            self.env.cr.commit()
            return

        if account.status != 'connected':

            if active_batch:
                # A scheduled batch should wait for reconnection instead of
                # converting every unsent contact into a delivery failure.
                active_batch.write({'state': 'scheduled'})
                self.write({'state': 'ready', 'active_batch_id': False})
                self.env.cr.commit()
                return

            error_text = 'WhatsApp account is not connected.'
            (self._invizia_sendable_recipients() if self.invizia_event_id else self.recipient_ids).filtered(
                lambda recipient: recipient.status in ('pending', 'sending')
            ).write({'status': 'failed', 'error_message': error_text})
            self.write({'state': 'failed'})
            self.env.cr.commit()
            return

        # ============================================================
        # CREATE COMMON TEMPORARY ATTACHMENT
        # ============================================================

        attachment_path = False

        if self.attachment_id:

            try:

                attachment_path = (
                    self._create_attachment_file(
                        self.attachment_id
                    )
                )

            except Exception as error:

                error_text = (
                    'Could not prepare attachment: '
                    f'{error}'
                )

                _logger.exception(
                    'Attachment preparation failed for campaign %s.',
                    self.id,
                )

                target_recipients = (
                    (active_batch.recipient_ids.filtered('invizia_selected') if self.invizia_event_id else active_batch.recipient_ids)
                    if active_batch
                    else (self._invizia_sendable_recipients() if self.invizia_event_id else self.recipient_ids)
                )
                target_recipients.filtered(
                    lambda recipient: recipient.status == 'pending'
                ).write({
                    'status': 'failed',
                    'error_message': error_text,
                })

                if active_batch:
                    active_batch.write({
                        'state': 'failed',
                        'completed_at': fields.Datetime.now(),
                    })
                self.write({
                    'state': 'failed',
                    'active_batch_id': False,
                })

                self.env.cr.commit()

                return

        try:

            # ========================================================
            # GET PENDING RECIPIENTS
            # ========================================================

            target_recipients = (
                (active_batch.recipient_ids.filtered('invizia_selected') if self.invizia_event_id else active_batch.recipient_ids)
                if active_batch
                else (self._invizia_sendable_recipients() if self.invizia_event_id else self.recipient_ids)
            )
            recipients = target_recipients.filtered(
                lambda recipient: recipient.status == 'pending'
            )

            _logger.info(
                'Campaign %s has %s pending recipient(s).',
                self.id,
                len(recipients),
            )

            # ========================================================
            # PROCESS RECIPIENTS ONE BY ONE
            # ========================================================

            for index, recipient in enumerate(recipients):

                self.invalidate_recordset(['state'])
                if self.state != 'sending':
                    _logger.info('Campaign %s paused/stopped; leaving undispatched recipients pending.', self.id)
                    break

                personalized_attachment_path = False
                attachment_filename = False

                # ----------------------------------------------------
                # MARK RECIPIENT AS SENDING
                # ----------------------------------------------------

                recipient.write({
                    'status': 'sending',
                    'error_message': False,
                })

                self.env.cr.commit()

                _logger.info(
                    'Campaign %s: sending recipient %s/%s '
                    '(recipient ID %s, phone %s).',
                    self.id,
                    index + 1,
                    len(recipients),
                    recipient.id,
                    recipient.phone,
                )

                # ----------------------------------------------------
                # PREPARE MESSAGE
                # ----------------------------------------------------

                try:

                    message = self._prepare_message(
                        recipient
                    )

                    recipient.write({
                        'personalized_message': message,
                    })

                    # ------------------------------------------------
                    # PREPARE PDF
                    # ------------------------------------------------

                    if attachment_path:

                        personalized_attachment_path = (
                            self._prepare_pdf_for_recipient(
                                recipient=recipient,
                                original_attachment_path=(
                                    attachment_path
                                ),
                            )
                        )

                        # --------------------------------------------
                        # PREPARE FILENAME
                        # --------------------------------------------

                        attachment_filename = (
                            self._prepare_attachment_filename(
                                recipient
                            )
                        )

                    # ------------------------------------------------
                    # SEND THROUGH WHATSAPP WORKER
                    # ------------------------------------------------

                    worker_url = (
                        account.worker_url or ''
                    ).rstrip('/')

                    if not worker_url:

                        raise Exception(
                            'WhatsApp Worker URL is not configured.'
                        )

                    # Send attachment bytes, not an Odoo-server filesystem path.
                    # The worker may run on another machine/container and cannot
                    # necessarily read Odoo's temporary attachment path.
                    attachment_base64 = None
                    attachment_mimetype = None
                    if personalized_attachment_path:
                        import mimetypes

                        with open(personalized_attachment_path, 'rb') as attachment_file:
                            attachment_base64 = base64.b64encode(
                                attachment_file.read()
                            ).decode('ascii')

                        attachment_mimetype = (
                            mimetypes.guess_type(attachment_filename or personalized_attachment_path)[0]
                            or 'application/pdf'
                        )

                    response = requests.post(
                        f'{worker_url}/messages/send',

                        json={
                            'accountId': str(
                                account.id
                            ),

                            'phone': recipient.phone,

                            'message': message,

                            'attachmentBase64': attachment_base64,
                            'attachmentMimetype': attachment_mimetype,
                            'attachmentPath': None,

                            'attachmentFilename': (
                                attachment_filename
                                if attachment_filename
                                else None
                            ),
                        },

                        timeout=120,
                    )

                    # ------------------------------------------------
                    # HTTP ERROR
                    # ------------------------------------------------

                    if response.status_code != 200:

                        raise Exception(
                            'WhatsApp Worker returned '
                            f'HTTP {response.status_code}: '
                            f'{response.text}'
                        )

                    # ------------------------------------------------
                    # PARSE RESPONSE
                    # ------------------------------------------------

                    try:

                        data = response.json()

                    except ValueError:

                        raise Exception(
                            'WhatsApp Worker returned '
                            'an invalid JSON response: '
                            f'{response.text}'
                        )

                    # ------------------------------------------------
                    # WORKER ERROR
                    # ------------------------------------------------

                    if not data.get('success'):

                        raise Exception(
                            data.get(
                                'error',
                                'WhatsApp Worker failed.',
                            )
                        )

                    # =================================================
                    # SUCCESS
                    # =================================================

                    sent_time = fields.Datetime.now()

                    recipient.write({
                        'status': 'sent',
                        'sent_at': sent_time,
                        'sent_attachment_filename': attachment_filename or False,
                        'error_message': False,
                    })

                    WorkerMessage = self.env[
                        'whatsapp.automation.message'
                    ]

                    WorkerMessage.create({
                        'campaign_id': self.id,

                        'recipient_id': recipient.id,

                        'batch_id': active_batch.id if active_batch else False,

                        'attempt_number': self.env[
                            'whatsapp.automation.message'
                        ].search_count([
                            ('recipient_id', '=', recipient.id),
                        ]) + 1,

                        'account_id': account.id,

                        'phone': recipient.phone,

                        'message': message,

                        'attachment_id': (
                            self.attachment_id.id
                            if self.attachment_id
                            else False
                        ),

                        'attachment_filename': attachment_filename or False,
                        'use_name_in_message': recipient.use_name_in_message,
                        'use_name_in_pdf': recipient.use_name_in_pdf,
                        'use_name_as_filename': recipient.use_name_as_filename,

                        'status': 'sent',

                        'sent_at': sent_time,
                    })

                    _logger.info(
                        'Campaign %s: recipient %s sent successfully.',
                        self.id,
                        recipient.phone,
                    )

                except Exception as error:

                    # =================================================
                    # FAILURE
                    # =================================================

                    error_text = str(error)

                    _logger.exception(
                        'Campaign %s: failed to send to %s.',
                        self.id,
                        recipient.phone,
                    )

                    recipient.write({
                        'status': 'failed',
                        'sent_attachment_filename': attachment_filename or False,
                        'error_message': error_text,
                    })

                    WorkerMessage = self.env[
                        'whatsapp.automation.message'
                    ]

                    WorkerMessage.create({
                        'campaign_id': self.id,

                        'recipient_id': recipient.id,

                        'batch_id': active_batch.id if active_batch else False,

                        'attempt_number': self.env[
                            'whatsapp.automation.message'
                        ].search_count([
                            ('recipient_id', '=', recipient.id),
                        ]) + 1,

                        'account_id': account.id,

                        'phone': recipient.phone,

                        'message': (
                            recipient.personalized_message
                            or ''
                        ),

                        'attachment_id': (
                            self.attachment_id.id
                            if self.attachment_id
                            else False
                        ),

                        'attachment_filename': attachment_filename or False,
                        'use_name_in_message': recipient.use_name_in_message,
                        'use_name_in_pdf': recipient.use_name_in_pdf,
                        'use_name_as_filename': recipient.use_name_as_filename,

                        'status': 'failed',

                        'error_message': error_text,
                    })

                finally:

                    # =================================================
                    # DELETE RECIPIENT-SPECIFIC PDF
                    # =================================================

                    if (
                        personalized_attachment_path
                        and personalized_attachment_path
                        != attachment_path
                    ):

                        try:

                            if os.path.exists(
                                personalized_attachment_path
                            ):
                                os.remove(
                                    personalized_attachment_path
                                )

                        except Exception:

                            _logger.warning(
                                'Could not delete temporary '
                                'personalized PDF: %s',
                                personalized_attachment_path,
                            )

                # ====================================================
                # COMMIT THIS RECIPIENT RESULT
                # ====================================================

                self.env.cr.commit()

                # ====================================================
                # DELAY BEFORE NEXT RECIPIENT
                # ====================================================

                if (
                    index < len(recipients) - 1
                    and self.delay_seconds > 0
                ):

                    time.sleep(
                        max(
                            self.delay_seconds,
                            0,
                        )
                    )

            # ========================================================
            # FINAL CAMPAIGN STATUS
            # ========================================================

            self.invalidate_recordset()

            # When a batch is active, calculate its result independently.
            # Without a batch, preserve the original whole-campaign behaviour.
            target_recipients = (
                (active_batch.recipient_ids.filtered('invizia_selected') if self.invizia_event_id else active_batch.recipient_ids)
                if active_batch
                else (self._invizia_sendable_recipients() if self.invizia_event_id else self.recipient_ids)
            )

            remaining_pending = target_recipients.filtered(
                lambda recipient: recipient.status in ('pending', 'sending')
            )
            failed_recipients = target_recipients.filtered(
                lambda recipient: recipient.status == 'failed'
            )
            sent_recipients = target_recipients.filtered(
                lambda recipient: recipient.status == 'sent'
            )

            _logger.info(
                'Campaign %s finished. Batch=%s Total=%s, Sent=%s, '
                'Failed=%s, Remaining=%s.',
                self.id,
                active_batch.id if active_batch else 'all',
                len(target_recipients),
                len(sent_recipients),
                len(failed_recipients),
                len(remaining_pending),
            )

            if self.state == 'paused':
                if active_batch:
                    active_batch.write({'state': 'paused'})
                # Keep active_batch_id so Resume continues only this batch.
            elif active_batch and not remaining_pending:
                active_batch.write({
                    'state': 'failed' if failed_recipients else 'done',
                    'completed_at': fields.Datetime.now(),
                })

                # Leave the campaign ready when it still has guests in
                # other batches or unassigned guests.
                other_pool = self._invizia_sendable_recipients() if self.invizia_event_id else self.recipient_ids
                other_pending = other_pool.filtered(
                    lambda recipient: recipient.status in ('pending', 'sending')
                    and recipient.batch_id != active_batch
                )
                self.write({
                    'active_batch_id': False,
                    'state': 'ready' if other_pending else (
                        'failed' if self.recipient_ids.filtered(
                            lambda recipient: recipient.status == 'failed'
                        ) else 'done'
                    ),
                })

            elif remaining_pending:
                self.write({'state': 'sending'})

            elif failed_recipients:
                self.write({'state': 'failed'})

            else:
                self.write({'state': 'done'})

            self.env.cr.commit()

        finally:

            # ========================================================
            # DELETE COMMON TEMPORARY ATTACHMENT
            # ========================================================

            if attachment_path:

                try:

                    if os.path.exists(
                        attachment_path
                    ):
                        os.remove(
                            attachment_path
                        )

                except Exception:

                    _logger.warning(
                        'Could not delete common temporary '
                        'attachment: %s',
                        attachment_path,
                    )