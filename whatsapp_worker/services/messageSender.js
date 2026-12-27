const fs = require("fs");
const { MessageMedia } = require("whatsapp-web.js");

function replacePlaceholders(template, data) {
  if (!template) return "";
  return template.replace(/{{\s*([^}]+?)\s*}}/g, (match, key) => {
    const value = data[key.trim()];
    return value === undefined || value === null ? "" : String(value);
  });
}

function normalizePhone(phone) {
  let number = String(phone || "").trim().replace(/\D/g, "");
  if (number.length === 10) number = "91" + number;
  return number;
}

async function resolveChatId(client, phone) {
  const normalizedPhone = normalizePhone(phone);
  if (!normalizedPhone) throw new Error("Invalid phone number");

  const numberId = await client.getNumberId(normalizedPhone);
  if (!numberId) {
    throw new Error(`${normalizedPhone} is not registered on WhatsApp`);
  }
  return numberId._serialized;
}

function buildMedia({
  attachmentPath,
  attachmentBase64,
  attachmentMimetype,
  attachmentFilename
}) {
  if (attachmentBase64) {
    let base64Data = String(attachmentBase64).trim();
    const dataUrlMatch = base64Data.match(/^data:[^;]+;base64,(.*)$/s);
    if (dataUrlMatch) base64Data = dataUrlMatch[1];
    base64Data = base64Data.replace(/\s/g, "");

    if (!base64Data || !/^[A-Za-z0-9+/]*={0,2}$/.test(base64Data)) {
      throw new Error("Attachment data is not valid base64.");
    }

    // Buffer validation catches malformed Base64 before it reaches WhatsApp.
    const buffer = Buffer.from(base64Data, "base64");
    if (!buffer.length) throw new Error("Attachment is empty or invalid.");

    return new MessageMedia(
      attachmentMimetype || "application/octet-stream",
      buffer.toString("base64"),
      attachmentFilename || undefined
    );
  }

  if (attachmentPath) {
    if (!fs.existsSync(attachmentPath)) {
      throw new Error(`Attachment not found on WhatsApp worker: ${attachmentPath}`);
    }
    return MessageMedia.fromFilePath(attachmentPath);
  }

  return null;
}

async function sendMessage({
  client,
  phone,
  message,
  attachmentPath,
  attachmentBase64,
  attachmentMimetype,
  attachmentFilename
}) {
  if (!client) throw new Error("WhatsApp client is missing.");

  const chatId = await resolveChatId(client, phone);
  const text = typeof message === "string" ? message.trim() : "";

  const media = buildMedia({
    attachmentPath,
    attachmentBase64,
    attachmentMimetype,
    attachmentFilename
  });

  if (media) {
    const options = {};
    if (text) options.caption = text;

    // Keep images displayed as images; send PDFs and other files as documents.
    if (!String(media.mimetype || "").startsWith("image/")) {
      options.sendMediaAsDocument = true;
    }

    return client.sendMessage(chatId, media, options);
  }

  if (!text) throw new Error("Message is empty and no attachment was provided.");
  return client.sendMessage(chatId, text);
}

module.exports = {
  replacePlaceholders,
  normalizePhone,
  sendMessage
};
