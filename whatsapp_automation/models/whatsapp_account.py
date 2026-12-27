import requests

from odoo import models, fields
from odoo.exceptions import UserError

class WhatsAppAccount(models.Model):
    _name = 'whatsapp.automation.account'
    _description = 'WhatsApp Account'
    _order = 'create_date desc'

    name = fields.Char(
        string='Account Name',
        required=True
    )

    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        required=True
    )

    phone = fields.Char(
        string='WhatsApp Number'
    )

    status = fields.Selection(
        [
            ('disconnected', 'Disconnected'),
            ('connecting', 'Connecting'),
            ('connected', 'Connected'),
        ],
        string='Connection Status',
        default='disconnected',
        required=True
    )

    session_id = fields.Char(
        string='Session ID',
        readonly=True,
        copy=False
    )

    last_connected_at = fields.Datetime(
        string='Last Connected',
        readonly=True
    )

    active = fields.Boolean(
        string='Active',
        default=True
    )

    worker_url = fields.Char(
        string='Worker URL',
        default='http://localhost:3001',
        required=True
    )

    def action_connect(self):
        self.ensure_one()

        try:
            response = requests.post(
                f'{self.worker_url}/accounts/{self.id}/connect',
                timeout=10
            )
        except requests.RequestException as error:
            raise UserError(
                f'Could not connect to WhatsApp Worker.\n\n{error}'
            )

        if response.status_code != 200:
            raise UserError(
                f'WhatsApp Worker returned an error:\n\n'
                f'{response.text}'
            )

        self.write({
            'status': 'connecting',
            'session_id': f'odoo_account_{self.id}',
        })

        return True

    def action_disconnect(self):
        self.ensure_one()

        try:
            response = requests.post(
                f'{self.worker_url}/accounts/{self.id}/disconnect',
                timeout=10
            )
        except requests.RequestException as error:
            raise UserError(
                f'Could not connect to WhatsApp Worker.\n\n{error}'
            )

        if response.status_code != 200:
            raise UserError(
                f'WhatsApp Worker returned an error:\n\n'
                f'{response.text}'
            )

        self.write({
            'status': 'disconnected',
            'session_id': False,
            'last_connected_at': False,
        })

        return True

    def action_refresh_status(self):
        self.ensure_one()

        try:
            response = requests.get(
                f'{self.worker_url}/accounts/{self.id}/status',
                timeout=10
            )
        except requests.RequestException as error:
            raise UserError(
                f'Could not connect to WhatsApp Worker.\n\n{error}'
            )

        if response.status_code != 200:
            raise UserError(
                f'WhatsApp Worker returned an error:\n\n'
                f'{response.text}'
            )

        data = response.json()

        if not data.get('success'):
            raise UserError(
                data.get(
                    'error',
                    'Could not get WhatsApp status.'
                )
            )

        worker_status = data.get(
            'status',
            'disconnected'
        )

        values = {
            'status': worker_status,
        }

        phone = data.get('phone')

        if phone:
            values['phone'] = phone

        if worker_status == 'connected':
            values['last_connected_at'] = fields.Datetime.now()

        self.write(values)

        return True