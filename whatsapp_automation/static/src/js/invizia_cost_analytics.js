/** @odoo-module **/

import { Component, onMounted, onWillStart, onWillUnmount, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

class InviziaCostAnalytics extends Component {
    static template = "whatsapp_automation.InviziaCostAnalytics";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            refreshing: false,
            error: null,
            campaigns: [],
            accounts: [],
            lastUpdated: null,
            period: "all",
        });
        this.refreshTimer = null;
        this.refreshInProgress = false;

        onWillStart(() => this.loadDashboard());
        onMounted(() => {
            // Keep the existing five-second live refresh behavior.
            this.refreshTimer = setInterval(() => this.loadDashboard(), 5000);
        });
        onWillUnmount(() => {
            if (this.refreshTimer) {
                clearInterval(this.refreshTimer);
            }
        });
    }

    async loadDashboard() {
        // Avoid overlapping RPC calls when a manual refresh and polling coincide.
        if (this.refreshInProgress) {
            return;
        }
        this.refreshInProgress = true;
        this.state.refreshing = true;
        try {
            const [campaigns, accounts] = await Promise.all([
                this.orm.searchRead(
                    "whatsapp.automation.campaign",
                    [],
                    ["name", "partner_id", "sent_count", "total_recipients", "failed_count", "pending_count", "state", "whatsapp_account_id", "create_date"],
                    { order: "create_date desc" }
                ),
                this.orm.searchRead(
                    "whatsapp.automation.account",
                    [],
                    ["name", "partner_id", "phone", "status", "last_connected_at"],
                    { order: "create_date desc" }
                ),
            ]);
            this.state.campaigns = campaigns;
            this.state.accounts = accounts;
            this.state.lastUpdated = new Date();
            this.state.error = null;
        } catch (error) {
            this.state.error = "Analytics could not be refreshed. Please check your administrator access and reload the page.";
        } finally {
            this.state.loading = false;
            this.state.refreshing = false;
            this.refreshInProgress = false;
        }
    }

    get visibleCampaigns() {
        if (this.state.period === "all") {
            return this.state.campaigns;
        }
        const days = Number(this.state.period);
        const cutoff = Date.now() - days * 24 * 60 * 60 * 1000;
        return this.state.campaigns.filter((campaign) => {
            if (!campaign.create_date) {
                return false;
            }
            // Odoo datetime strings are UTC values without a trailing timezone marker.
            const created = new Date(`${campaign.create_date.replace(" ", "T")}Z`).getTime();
            return Number.isFinite(created) && created >= cutoff;
        });
    }

    get totalSent() {
        return this.visibleCampaigns.reduce((sum, campaign) => sum + (campaign.sent_count || 0), 0);
    }

    get totalFailed() {
        return this.visibleCampaigns.reduce((sum, campaign) => sum + (campaign.failed_count || 0), 0);
    }

    get totalPending() {
        return this.visibleCampaigns.reduce((sum, campaign) => sum + (campaign.pending_count || 0), 0);
    }

    get estimatedCost() {
        // Internal estimate only. The unit rate is intentionally never displayed.
        return this.totalSent * 0.05;
    }

    get activeCampaigns() {
        return this.visibleCampaigns.filter((campaign) => campaign.state === "sending").length;
    }

    get connectedAccounts() {
        return this.state.accounts.filter((account) => account.status === "connected").length;
    }

    get customerIds() {
        const ids = new Set();
        for (const campaign of this.state.campaigns) {
            if (campaign.partner_id && campaign.partner_id[0]) {
                ids.add(campaign.partner_id[0]);
            }
        }
        for (const account of this.state.accounts) {
            if (account.partner_id && account.partner_id[0]) {
                ids.add(account.partner_id[0]);
            }
        }
        return [...ids];
    }

    get currencyTotal() {
        return this.formatMoney(this.estimatedCost);
    }

    get periodLabel() {
        return this.state.period === "all" ? "All time" : `Last ${this.state.period} days`;
    }

    formatMoney(value) {
        return new Intl.NumberFormat("en-US", {
            style: "currency",
            currency: "USD",
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        }).format(value || 0);
    }

    setPeriodAll() {
        this.state.period = "all";
    }

    setPeriod30() {
        this.state.period = "30";
    }

    setPeriod90() {
        this.state.period = "90";
    }

    async openCampaigns() {
        await this.action.doAction({
            type: "ir.actions.act_window",
            name: "Campaign Analytics",
            res_model: "whatsapp.automation.campaign",
            views: [[false, "list"], [false, "form"]],
            domain: this.state.period === "all" ? [] : [["create_date", ">=", this.dateCutoff()]],
            target: "current",
        });
    }

    async openAccounts() {
        await this.action.doAction({
            type: "ir.actions.act_window",
            name: "WhatsApp Accounts",
            res_model: "whatsapp.automation.account",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    async openCustomers() {
        await this.action.doAction({
            type: "ir.actions.act_window",
            name: "Customers with Invizia Activity",
            res_model: "res.partner",
            views: [[false, "list"], [false, "form"]],
            domain: [["id", "in", this.customerIds]],
            target: "current",
        });
    }

    dateCutoff() {
        const cutoff = new Date(Date.now() - Number(this.state.period) * 24 * 60 * 60 * 1000);
        const pad = (value) => String(value).padStart(2, "0");
        return `${cutoff.getUTCFullYear()}-${pad(cutoff.getUTCMonth() + 1)}-${pad(cutoff.getUTCDate())} ${pad(cutoff.getUTCHours())}:${pad(cutoff.getUTCMinutes())}:${pad(cutoff.getUTCSeconds())}`;
    }

    progress(campaign) {
        const total = campaign.total_recipients || 0;
        if (!total) {
            return 0;
        }
        return Math.min(100, Math.round(((campaign.sent_count || 0) / total) * 100));
    }

    get updatedLabel() {
        if (!this.state.lastUpdated) {
            return "Waiting for first sync";
        }
        return this.state.lastUpdated.toLocaleTimeString();
    }
}

registry.category("actions").add("invizia_cost_analytics", InviziaCostAnalytics);
