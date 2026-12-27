require("dotenv").config();

const express = require("express");
const cors = require("cors");

const {
  createClient,
  getClient,
  hasClient,
  getStatus,
  restartClient,
  disconnectClient
} = require("./services/clientManager");

const { sendMessage } = require("./services/messageSender");

const app = express();

// Base64 increases file size by roughly 33%, so allow a suitable JSON limit.
// Keep this middleware before all routes.
app.use(cors());
app.use(express.json({ limit: "50mb" }));
app.use(express.urlencoded({ extended: true, limit: "50mb" }));

app.get("/health", (req, res) => {
  res.json({ success: true, service: "whatsapp-worker" });
});

app.post("/accounts/:accountId/connect", async (req, res) => {
  try {
    const accountId = String(req.params.accountId);
    if (hasClient(accountId)) {
      return res.json({
        success: true,
        message: "Account is already connecting or connected",
        status: getStatus(accountId).status
      });
    }

    createClient(accountId);
    return res.json({
      success: true,
      message: "WhatsApp client initialization started"
    });
  } catch (error) {
    console.error("Account connection error:", error);
    return res.status(500).json({ success: false, error: error.message });
  }
});

app.get("/accounts/:accountId/status", (req, res) => {
  try {
    const accountId = String(req.params.accountId);
    return res.json({ success: true, accountId, ...getStatus(accountId) });
  } catch (error) {
    console.error("Status error:", error);
    return res.status(500).json({ success: false, error: error.message });
  }
});

app.post("/accounts/:accountId/disconnect", async (req, res) => {
  try {
    await disconnectClient(String(req.params.accountId));
    return res.json({ success: true, message: "WhatsApp account disconnected" });
  } catch (error) {
    console.error("Disconnect error:", error);
    return res.status(500).json({ success: false, error: error.message });
  }
});

app.post("/messages/send", async (req, res) => {
  const body = req.body || {};

  try {
    const {
      accountId,
      phone,
      message,
      attachmentPath,
      attachmentBase64,
      attachmentMimetype,
      attachmentFilename
    } = body;

    if (accountId === undefined || accountId === null || String(accountId).trim() === "") {
      return res.status(400).json({ success: false, error: "accountId is required." });
    }
    if (!phone) {
      return res.status(400).json({ success: false, error: "phone is required." });
    }

    const id = String(accountId);
    let client = getClient(id);

    if (!client) {
      return res.status(400).json({
        success: false,
        error: "WhatsApp account is not connected. Connect it and wait for status=connected."
      });
    }

    if (getStatus(id).status !== "connected") {
      return res.status(400).json({
        success: false,
        error: "WhatsApp account is not ready yet."
      });
    }

    const send = (activeClient) => sendMessage({
      client: activeClient,
      phone,
      message,
      attachmentPath,
      attachmentBase64,
      attachmentMimetype,
      attachmentFilename
    });

    try {
      const result = await send(client);
      return res.json({ success: true, messageId: extractMessageId(result) });
    } catch (error) {
      console.error("Message sending error:", error);

      if (!isDetachedFrameError(error)) {
        return res.status(500).json({ success: false, error: error.message });
      }

      try {
        console.log(`Detached WhatsApp frame for account ${id}; restarting and retrying once.`);
        client = await restartClient(id);
        const retryResult = await send(client);
        return res.json({
          success: true,
          messageId: extractMessageId(retryResult),
          retried: true
        });
      } catch (retryError) {
        console.error("Message sending failed after restart:", retryError);
        return res.status(500).json({ success: false, error: retryError.message });
      }
    }
  } catch (error) {
    console.error("Unexpected message route error:", error);
    return res.status(500).json({ success: false, error: error.message });
  }
});

function isDetachedFrameError(error) {
  const message = String(error?.message || error || "");
  return message.includes("Attempted to use detached Frame") ||
    message.includes("detached Frame");
}

function extractMessageId(result) {
  return result?.id?._serialized || null;
}

// Return a readable response for requests rejected by Express's JSON size limit.
app.use((error, req, res, next) => {
  if (error?.type === "entity.too.large" || error?.status === 413) {
    return res.status(413).json({
      success: false,
      error: "Attachment request is too large. Current worker JSON limit is 50 MB. Try a smaller file."
    });
  }
  return next(error);
});

const PORT = process.env.PORT || 3001;
app.listen(PORT, () => {
  console.log(`WhatsApp Worker running on http://localhost:${PORT}`);
});
