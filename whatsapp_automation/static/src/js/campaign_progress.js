
/** @odoo-module **/

import { FormController } from "@web/views/form/form_controller";
import { patch } from "@web/core/utils/patch";
import { onMounted, onWillUnmount } from "@odoo/owl";

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);

        this._waProgressTimer = null;
        this._waProgressBusy = false;
        this._waProgressLastSignature = null;
        this._waProgressOrm = this.env.services.orm;

        onMounted(() => {
            if (this.props.resModel !== "whatsapp.automation.campaign") {
                return;
            }

            console.info("WhatsApp live polling initialized");

            // Start polling even if the record ID is not ready yet.
            this._refreshWhatsAppCampaign();

            this._waProgressTimer = setInterval(
                () => this._refreshWhatsAppCampaign(),
                2000
            );
        });

        onWillUnmount(() => {
            this._stopWhatsAppProgressPolling();
        });
    },

    async _refreshWhatsAppCampaign() {
        if (this._waProgressBusy || !this._waProgressOrm) {
            return;
        }

        const root = this.model?.root;
        const campaignId = root?.resId;

        // Retry on the next interval if the record is not ready.
        if (!campaignId) {
            return;
        }

        this._waProgressBusy = true;

        try {
            const rows = await this._waProgressOrm.read(
                "whatsapp.automation.campaign",
                [campaignId],
                [
                    "state",
                    "total_recipients",
                    "sending_count",
                    "sent_count",
                    "failed_count",
                    "pending_count",
                    "progress_percent",
                    "progress_label",
                    "recipient_ids",
                ]
            );

            if (!rows?.length || this.model?.root?.resId !== campaignId) {
                return;
            }

            const campaign = rows[0];
            console.log("WA POLLING SERVER RESPONSE:", {
                state: campaign.state,
                sent: campaign.sent_count,
                failed: campaign.failed_count,
                pending: campaign.pending_count,
            });
            const recipientIds = campaign.recipient_ids || [];

            let recipientSignature = [];

            if (recipientIds.length) {
                const recipients = await this._waProgressOrm.read(
                    "whatsapp.automation.campaign.recipient",
                    recipientIds,
                    ["status", "sent_at", "error_message"]
                );

                recipientSignature = recipients.map((recipient) => [
                    recipient.id,
                    recipient.status,
                    recipient.sent_at,
                    recipient.error_message,
                ]);
            }

            if (this.model?.root?.resId !== campaignId) {
                return;
            }

            const signature = JSON.stringify([
                campaign.state,
                campaign.total_recipients,
                campaign.sending_count,
                campaign.sent_count,
                campaign.failed_count,
                campaign.pending_count,
                campaign.progress_percent,
                campaign.progress_label,
                recipientSignature,
            ]);

            if (signature !== this._waProgressLastSignature) {
                this._waProgressLastSignature = signature;

                console.info("WhatsApp campaign progress changed", {
                    campaignId,
                    state: campaign.state,
                    sent: campaign.sent_count,
                    failed: campaign.failed_count,
                    pending: campaign.pending_count,
                    recipients: recipientSignature,
                });

                // Reload campaign and its One2many recipient records.
                await root.load();
            }

            if (
                campaign.state === "done" ||
                campaign.state === "failed"
            ) {
                this._stopWhatsAppProgressPolling();
            }

        } catch (error) {
            console.warn(
                "WhatsApp campaign progress polling failed:",
                error
            );
        } finally {
            this._waProgressBusy = false;
        }
    },

    _stopWhatsAppProgressPolling() {
        if (this._waProgressTimer) {
            clearInterval(this._waProgressTimer);
            this._waProgressTimer = null;

            console.info("WhatsApp campaign polling stopped");
        }
    },
});
