// Фейковий Telegram Bot API для сценарію автоматизації (n8n): приймає виклики ботів, запамʼятовує їх і віддає тесту.
//   POST /bot<токен>/<метод>  → відповідь у форматі Telegram; токен звіряється зі змінною FAKE_TELEGRAM_TOKEN (інакше 401)
//   GET  /__requests          → усі прийняті виклики [{method, body, message_id?}] у порядку надходження
//   DELETE /__requests        → очистити журнал (вебхук, зареєстрований через setWebhook, лишається)
// Чат FAKE_TELEGRAM_BLOCKED_CHAT на sendMessage відповідає 403, як Telegram, коли користувач заблокував бота.
import { createServer } from "node:http";

const token = process.env.FAKE_TELEGRAM_TOKEN ?? "";
const blockedChat = Number(process.env.FAKE_TELEGRAM_BLOCKED_CHAT ?? "0");
const port = Number(process.env.PORT ?? "8081");

/** @type {{method: string, body: any, message_id?: number}[]} */
let requests = [];
let webhook = { url: "", secret_token: "" };
let messageId = 100;

function send(res, status, payload) {
  const text = JSON.stringify(payload);
  res.writeHead(status, { "content-type": "application/json", "content-length": Buffer.byteLength(text) });
  res.end(text);
}

function telegram(res, method, body) {
  switch (method) {
    case "setWebhook":
      webhook = { url: body.url ?? "", secret_token: body.secret_token ?? "" };
      return send(res, 200, { ok: true, result: true, description: "Webhook was set" });
    case "getWebhookInfo":
      return send(res, 200, { ok: true, result: { url: webhook.url, has_custom_certificate: false, pending_update_count: 0 } });
    case "deleteWebhook":
      webhook = { url: "", secret_token: "" };
      return send(res, 200, { ok: true, result: true });
    case "getMe":
      return send(res, 200, { ok: true, result: { id: 1, is_bot: true, first_name: "joboffer e2e", username: "joboffer_e2e_bot" } });
    case "sendMessage":
      if (Number(body.chat_id) === blockedChat) {
        return send(res, 403, { ok: false, error_code: 403, description: "Forbidden: bot was blocked by the user" });
      }
      messageId += 1;
      requests.at(-1).message_id = messageId;
      return send(res, 200, { ok: true, result: { message_id: messageId, chat: { id: Number(body.chat_id), type: "private" }, date: 0, text: body.text } });
    case "editMessageText":
      return send(res, 200, { ok: true, result: { message_id: Number(body.message_id), chat: { id: Number(body.chat_id), type: "private" }, date: 0, text: body.text } });
    case "answerCallbackQuery":
      return send(res, 200, { ok: true, result: true });
    default:
      return send(res, 404, { ok: false, error_code: 404, description: `Not Found: ${method}` });
  }
}

createServer((req, res) => {
  const chunks = [];
  req.on("data", (chunk) => chunks.push(chunk));
  req.on("end", () => {
    const path = new URL(req.url ?? "/", "http://fake").pathname;
    if (path === "/__requests") {
      if (req.method === "DELETE") {
        requests = [];
        return send(res, 200, { ok: true });
      }
      return send(res, 200, { requests, webhook });
    }
    const match = /^\/bot([^/]+)\/([A-Za-z]+)$/.exec(path);
    if (!match) return send(res, 404, { ok: false, error_code: 404, description: "Not Found" });
    if (match[1] !== token) return send(res, 401, { ok: false, error_code: 401, description: "Unauthorized" });
    let body = {};
    try {
      body = chunks.length > 0 ? JSON.parse(Buffer.concat(chunks).toString("utf8")) : {};
    } catch {
      return send(res, 400, { ok: false, error_code: 400, description: "Bad Request: invalid JSON" });
    }
    requests.push({ method: match[2], body });
    return telegram(res, match[2], body);
  });
}).listen(port, "0.0.0.0", () => console.log(`fake telegram on :${port}`));
