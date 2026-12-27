# Smart Invitation Automation

**A smarter way to create, manage, and send personalized event invitations through WhatsApp.**

Smart Invitation Automation is an event-based invitation management platform built using **Odoo 18 and Node.js**. It helps event organizers, wedding planners, and businesses manage guest lists, create event campaigns, personalize invitations, and send them directly through WhatsApp.

The platform combines Odoo's business management capabilities with a Node.js WhatsApp worker to simplify invitation management and delivery.

---

## ✨ Key Features

- **Event-Based Campaigns** – Create separate invitation campaigns for events such as Haldi, Mehndi, Sangeet, Wedding, and Reception.
- **Guest Management** – Manage guest information and organize recipients for different events.
- **CSV Import** – Import guest lists in bulk using CSV files.
- **WhatsApp Integration** – Connect WhatsApp accounts and send invitations through WhatsApp Web.
- **Personalized Messages** – Use dynamic placeholders to customize messages for individual guests.
- **Invitation Attachments** – Send invitation cards and PDF documents.
- **Campaign Scheduling** – Schedule invitations for future delivery.
- **Delivery Tracking** – Track sent, pending, and failed invitations.
- **Batch Management** – Organize invitation deliveries into manageable batches.
- **Failure Handling** – Track failed deliveries and support retry workflows.

---

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| Odoo 18 | Backend and business management |
| Python | Custom Odoo module development |
| XML | Odoo views and UI configuration |
| JavaScript | Frontend functionality |
| Node.js | WhatsApp worker |
| whatsapp-web.js | WhatsApp Web integration |
| PostgreSQL | Database |
| Git & GitHub | Version control |

---

## 📁 Project Structure

```text
smart-invitation-automation/
│
├── whatsapp_automation/
│   ├── data/
│   ├── models/
│   ├── reports/
│   ├── security/
│   ├── services/
│   ├── static/
│   ├── utils/
│   ├── views/
│   ├── __init__.py
│   ├── __manifest__.py
│   └── .gitignore
│
├── whatsapp_worker/
│   ├── patches/
│   ├── services/
│   ├── server.js
│   ├── package.json
│   ├── package-lock.json
│   └── .gitignore
│
└── README.md
```

---

## ⚙️ Prerequisites

Before installing the project, make sure you have:

- Python 3.12
- Odoo 18
- PostgreSQL
- Node.js and npm
- Google Chrome or compatible Chromium browser
- Git

---

## 🚀 Installation & Setup

### 1. Clone the Repository

```bash
git clone https://github.com/Arshilbhingradiya/smart-invitation-automation.git
```

Navigate to the project directory:

```bash
cd smart-invitation-automation
```

### 2. Set Up the Odoo Module

Copy the `whatsapp_automation` folder into your Odoo custom addons directory.

Example:

```text
D:\Odoo\custom_addons\whatsapp_automation
```

Add the custom addons directory to your Odoo configuration:

```ini
addons_path = D:\Odoo\odoo\addons,D:\Odoo\custom_addons
```

Restart Odoo and update the Apps List.

Install **WhatsApp Automation** from the Odoo Apps menu.

### 3. Set Up the WhatsApp Worker

Navigate to the worker directory:

```bash
cd whatsapp_worker
```

Install dependencies:

```bash
npm install
```

Configure the worker using the environment variables and settings required by your local `server.js` implementation.

Start the worker using the start command configured in `package.json`.

### 4. Connect Odoo with the Worker

Configure the worker URL in the WhatsApp account settings in Odoo.

For local development, the worker may run at:

```text
http://localhost:3001
```

Make sure the Odoo server can communicate with the Node.js worker.

---

## 🔄 How It Works

1. Create an event or invitation campaign in Odoo.
2. Import or select the required guest list.
3. Connect a WhatsApp account.
4. Prepare the invitation message and attachment.
5. Personalize messages using supported placeholders.
6. Send invitations immediately or schedule them.
7. Monitor campaign progress and delivery status.

### Example Use Case

A wedding planner wants to send invitations for multiple functions.

| Function | Selected Guests |
|---|---:|
| Haldi | 80 |
| Sangeet | 190 |
| Wedding | 300 |

The planner can create separate campaigns and select the appropriate guests for each function without managing multiple spreadsheets manually.

---

## 🔐 Security & Privacy

- Keep credentials and environment variables private.
- Do not commit `.env` files or WhatsApp session data.
- Keep authentication/session folders out of Git.
- Protect guest contact information.
- Restrict access to sensitive campaign and guest data.

**Important:** This project uses `whatsapp-web.js`, which interacts with WhatsApp Web. It is not the official WhatsApp Business Cloud API. Use responsibly and follow WhatsApp's applicable terms and policies.

---

## 📌 Project Status

<kbd>Under Active Development</kbd>

This project is continuously evolving, with improvements to campaign management, WhatsApp connectivity, guest management, and invitation automation.

---

## 🎯 Project Goal

Our goal is to make event invitation management simpler, faster, and more organized by bringing guest management, personalized invitations, and WhatsApp communication together in one platform.

---

## 👨‍💻 Author

**Arshil Bhingradiya**

GitHub: [@Arshilbhingradiya](https://github.com/Arshilbhingradiya)

---

## 📄 License

No license has been specified yet. All rights are reserved unless a license is added to this repository.
