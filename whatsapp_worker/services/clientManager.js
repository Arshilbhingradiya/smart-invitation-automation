const { Client, LocalAuth } = require("whatsapp-web.js");
const qrcode = require("qrcode-terminal");

const clients = new Map();
const accountStates = new Map();
const readyWaiters = new Map();
const initializing = new Map();
const restarting = new Map();

function getDefaultState() {
  return { status: "disconnected", phone: null, qr: null };
}

/**
 * Create one WhatsApp client per Odoo account.
 * Repeated connect requests reuse the existing client instead of launching
 * another Chrome process against the same LocalAuth directory.
 */
function createClient(accountId) {
  accountId = String(accountId);

  const existing = clients.get(accountId);
  if (existing) return existing;

  // A previous initialization may still be in progress.
  if (initializing.has(accountId)) {
    return clients.get(accountId);
  }

  accountStates.set(accountId, {
    status: "connecting",
    phone: null,
    qr: null
  });

  const client = new Client({
    authStrategy: new LocalAuth({
      clientId: `odoo_account_${accountId}`,
      dataPath: "./sessions"
    }),
    puppeteer: {
      headless: false,
      executablePath: "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
      args: [
        "--disable-dev-shm-usage",
        "--no-sandbox",
        "--disable-setuid-sandbox"
      ]
    }
  });

  // Register the client before initialize() so concurrent requests see it.
  clients.set(accountId, client);

  client.on("qr", (qr) => {
    console.log(`QR CODE FOR ACCOUNT ${accountId}`);
    qrcode.generate(qr, { small: true });
    accountStates.set(accountId, {
      status: "connecting",
      phone: null,
      qr
    });
  });

  client.on("authenticated", () => {
    console.log(`Authenticated: account ${accountId}`);
    accountStates.set(accountId, {
      status: "connecting",
      phone: null,
      qr: null
    });
  });

  client.on("ready", () => {
    console.log(`WhatsApp ready: account ${accountId}`);
    let phone = null;

    try {
      phone = client.info?.wid?.user || null;
    } catch (error) {
      console.error("Could not get WhatsApp phone number:", error.message);
    }

    accountStates.set(accountId, {
      status: "connected",
      phone,
      qr: null
    });
    resolveReadyWaiters(accountId);
  });

  client.on("auth_failure", (message) => {
    console.error(`Authentication failed for account ${accountId}:`, message);
    accountStates.set(accountId, {
      status: "disconnected",
      phone: null,
      qr: null,
      error: String(message)
    });
    rejectReadyWaiters(accountId, new Error(`WhatsApp authentication failed: ${message}`));
    if (clients.get(accountId) === client) clients.delete(accountId);
  });

  client.on("disconnected", (reason) => {
    console.log(`WhatsApp disconnected for account ${accountId}:`, reason);
    accountStates.set(accountId, {
      status: "disconnected",
      phone: null,
      qr: null,
      error: String(reason)
    });
    rejectReadyWaiters(accountId, new Error(`WhatsApp disconnected: ${reason}`));
    if (clients.get(accountId) === client) clients.delete(accountId);
  });

  const initPromise = client.initialize()
    .catch(async (error) => {
      console.error(`Could not initialize WhatsApp account ${accountId}:`, error);
      accountStates.set(accountId, {
        status: "disconnected",
        phone: null,
        qr: null,
        error: error.message
      });
      rejectReadyWaiters(accountId, error);

      if (clients.get(accountId) === client) clients.delete(accountId);

      // Best-effort cleanup. Do not remove the LocalAuth session.
      try {
        await client.destroy();
      } catch (_) {
        // Chrome may already have exited.
      }
    })
    .finally(() => {
      if (initializing.get(accountId) === initPromise) {
        initializing.delete(accountId);
      }
    });

  initializing.set(accountId, initPromise);
  return client;
}

function getClient(accountId) {
  return clients.get(String(accountId));
}

function hasClient(accountId) {
  return clients.has(String(accountId));
}

function getStatus(accountId) {
  return accountStates.get(String(accountId)) || getDefaultState();
}

function waitForReady(accountId, timeoutMs = 60000) {
  accountId = String(accountId);

  if (getStatus(accountId).status === "connected") {
    return Promise.resolve();
  }

  return new Promise((resolve, reject) => {
    const waiter = { resolve, reject, timer: null };

    waiter.timer = setTimeout(() => {
      removeWaiter(accountId, waiter);
      reject(new Error(`Timed out waiting for WhatsApp account ${accountId} to become ready.`));
    }, timeoutMs);

    if (!readyWaiters.has(accountId)) readyWaiters.set(accountId, []);
    readyWaiters.get(accountId).push(waiter);
  });
}

function resolveReadyWaiters(accountId) {
  const waiters = readyWaiters.get(String(accountId)) || [];
  for (const waiter of waiters) {
    clearTimeout(waiter.timer);
    waiter.resolve();
  }
  readyWaiters.delete(String(accountId));
}

function rejectReadyWaiters(accountId, error) {
  const waiters = readyWaiters.get(String(accountId)) || [];
  for (const waiter of waiters) {
    clearTimeout(waiter.timer);
    waiter.reject(error);
  }
  readyWaiters.delete(String(accountId));
}

function removeWaiter(accountId, target) {
  const key = String(accountId);
  const remaining = (readyWaiters.get(key) || []).filter((item) => item !== target);
  if (remaining.length) readyWaiters.set(key, remaining);
  else readyWaiters.delete(key);
}

async function restartClient(accountId) {
  accountId = String(accountId);

  if (restarting.has(accountId)) return restarting.get(accountId);

  const restartPromise = (async () => {
    const oldClient = clients.get(accountId);

    console.log(`Restarting WhatsApp client for account ${accountId}...`);
    accountStates.set(accountId, {
      status: "connecting",
      phone: null,
      qr: null
    });

    rejectReadyWaiters(accountId, new Error("WhatsApp client is restarting."));
    clients.delete(accountId);

    if (oldClient) {
      try {
        await oldClient.destroy();
      } catch (error) {
        console.error(`Error destroying old client ${accountId}:`, error.message);
      }
    }

    // Wait for Chrome to release the LocalAuth profile lock.
    await new Promise((resolve) => setTimeout(resolve, 2000));

    createClient(accountId);
    await waitForReady(accountId, 90000);

    console.log(`WhatsApp client restarted successfully for account ${accountId}.`);
    return getClient(accountId);
  })().finally(() => restarting.delete(accountId));

  restarting.set(accountId, restartPromise);
  return restartPromise;
}

async function disconnectClient(accountId) {
  accountId = String(accountId);
  const client = clients.get(accountId);

  clients.delete(accountId);
  rejectReadyWaiters(accountId, new Error("WhatsApp account disconnected."));

  if (client) {
    try {
      await client.destroy();
    } catch (error) {
      console.error(`Error destroying WhatsApp client ${accountId}:`, error.message);
    }
  }

  accountStates.set(accountId, getDefaultState());
}

module.exports = {
  createClient,
  getClient,
  hasClient,
  getStatus,
  waitForReady,
  restartClient,
  disconnectClient
};
