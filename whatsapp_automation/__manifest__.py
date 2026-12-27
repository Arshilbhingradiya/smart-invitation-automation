{
    'name': 'WhatsApp Automation',
    'version': '18.0.1.1.0',
    'category': 'Tools',
    'summary': 'WhatsApp campaign and invitation automation',
    'description': """
        WhatsApp Automation

        Features:
        - Multiple WhatsApp accounts
        - WhatsApp campaigns
        - CSV recipients
        - Dynamic placeholders
        - Text messages
        - Image/PDF attachments
        - Personalized messages
        - Message history
        - Date/time based automatic sending schedules
        - Persistent CSV recipient list and daily batch history with attempt tracking
        - Day-wise campaign sending batches
        - Batch-wise recipient counts and reports
    """,
    'author': 'Arshil',
    'depends': ['base', 'web', 'website'],
    'data': [
        'security/ir.model.access.csv',
        
        'reports/whatsapp_campaign_report.xml',
        'views/whatsapp_account_views.xml',
        'views/whatsapp_campaign_views.xml',
        'views/whatsapp_campaign_batch_views.xml',
        'views/whatsapp_campaign_batch_wizard_views.xml',
        'views/whatsapp_message_views.xml',
        'views/invizia_crm_views.xml',
        'views/invizia_cost_analytics_views.xml',
        'views/website_templates.xml',
        'data/whatsapp_campaign_cron.xml',
        
    ],
    'assets': {
        'web.assets_frontend': [
            'whatsapp_automation/static/src/css/invizia_website.css',
        ],
        'web.assets_backend': [
            'whatsapp_automation/static/src/js/campaign_progress.js',
            'whatsapp_automation/static/src/js/invizia_cost_analytics.js',
            'whatsapp_automation/static/src/xml/invizia_cost_analytics.xml',
            'whatsapp_automation/static/src/css/invizia_cost_analytics.css',
        ],
    },
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}