class WhatsAppAPI:
    """
    Service responsible for communicating
    with the WhatsApp Cloud API.
    """

    def __init__(self, access_token, phone_number_id):
        self.access_token = access_token
        self.phone_number_id = phone_number_id