import { createHash, randomBytes } from "node:crypto";

import type { Page } from "@playwright/test";

import { webUrl, type TestUser } from "./stack";

const CALLBACK = "http://127.0.0.1:18999/callback";

const b64url = (bytes: Buffer) => bytes.toString("base64url");

interface JsonRpcReply {
  result?: { isError?: boolean; structuredContent?: unknown; content?: { type: string; text?: string }[] };
  error?: { message: string };
}

/** Тіло відповіді MCP: звичайний JSON або SSE-потік з одним повідомленням. */
function parseReply(body: string): JsonRpcReply {
  const data = body
    .split("\n")
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice(5).trim());
  return JSON.parse(data.length > 0 ? (data.at(-1) as string) : body) as JsonRpcReply;
}

/**
 * Агент (клієнт MCP) користувача: справжній OAuth 2.1 — реєстрація клієнта (DCR), PKCE, вхід на екрані згоди логін-гейта
 * в браузері, обмін коду на токен — і виклики тулів через `/mcp` того самого origin, що й веб.
 */
export class McpAgent {
  private nextId = 1;

  private constructor(
    private readonly token: string,
    private sessionId: string | null,
  ) {}

  static async connect(page: Page, user: TestUser): Promise<McpAgent> {
    const base = webUrl();
    const registered = await fetch(`${base}/mcp/register`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        client_name: "E2E-агент",
        redirect_uris: [CALLBACK],
        grant_types: ["authorization_code", "refresh_token"],
        response_types: ["code"],
        token_endpoint_auth_method: "none",
        scope: "joboffer",
      }),
    });
    if (registered.status !== 201) {
      throw new Error(`реєстрація клієнта MCP: ${registered.status} ${await registered.text()}`);
    }
    const { client_id: clientId } = (await registered.json()) as { client_id: string };

    const verifier = b64url(randomBytes(32));
    const state = b64url(randomBytes(8));
    const authorize = new URL(`${base}/mcp/authorize`);
    authorize.search = new URLSearchParams({
      response_type: "code",
      client_id: clientId,
      redirect_uri: CALLBACK,
      code_challenge: b64url(createHash("sha256").update(verifier).digest()),
      code_challenge_method: "S256",
      scope: "joboffer",
      state,
      resource: `${base}/mcp`,
    }).toString();

    // Код повертається редиректом на адресу клієнта: там ніхто не слухає, браузеру досить побачити запит.
    await page.route(`${CALLBACK}*`, (route) => route.fulfill({ status: 200, body: "ok" }));
    const callback = page.waitForRequest((request) => request.url().startsWith(CALLBACK));
    await page.goto(authorize.toString());
    await page.getByLabel("Email").fill(user.email);
    await page.getByLabel("Пароль").fill(user.password);
    await page.getByRole("button", { name: "Увійти" }).click();
    const returned = new URL((await callback).url());
    if (returned.searchParams.get("state") !== state) {
      throw new Error("state у відповіді гейта не збігається");
    }
    const code = returned.searchParams.get("code");
    if (code === null) {
      throw new Error(`гейт не видав код: ${returned.search}`);
    }

    const issued = await fetch(`${base}/mcp/token`, {
      method: "POST",
      headers: { "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        grant_type: "authorization_code",
        code,
        redirect_uri: CALLBACK,
        client_id: clientId,
        code_verifier: verifier,
        resource: `${base}/mcp`,
      }),
    });
    if (issued.status !== 200) {
      throw new Error(`обмін коду на токен: ${issued.status} ${await issued.text()}`);
    }
    const { access_token: token } = (await issued.json()) as { access_token: string };

    const agent = new McpAgent(token, null);
    await agent.rpc("initialize", {
      protocolVersion: "2025-06-18",
      capabilities: {},
      clientInfo: { name: "joboffer-e2e", version: "0.0.0" },
    });
    await agent.notify("notifications/initialized");
    return agent;
  }

  private async send(message: object): Promise<Response> {
    const headers: Record<string, string> = {
      "content-type": "application/json",
      accept: "application/json, text/event-stream",
      authorization: `Bearer ${this.token}`,
      "mcp-protocol-version": "2025-06-18",
    };
    if (this.sessionId !== null) {
      headers["mcp-session-id"] = this.sessionId;
    }
    const response = await fetch(`${webUrl()}/mcp`, { method: "POST", headers, body: JSON.stringify(message) });
    this.sessionId = response.headers.get("mcp-session-id") ?? this.sessionId;
    return response;
  }

  private async notify(method: string): Promise<void> {
    await this.send({ jsonrpc: "2.0", method });
  }

  private async rpc(method: string, params: object): Promise<JsonRpcReply> {
    const response = await this.send({ jsonrpc: "2.0", id: this.nextId++, method, params });
    const reply = parseReply(await response.text());
    if (!response.ok || reply.error !== undefined) {
      throw new Error(`MCP ${method}: ${response.status} ${reply.error?.message ?? ""}`);
    }
    return reply;
  }

  /** Викликає тул і повертає його структуровану відповідь; помилку тулу (`isError`) кидає як виняток з її текстом. */
  async call<T>(tool: string, args: object = {}): Promise<T> {
    const { result } = await this.rpc("tools/call", { name: tool, arguments: args });
    const text = result?.content?.find((part) => part.type === "text")?.text ?? "";
    if (result === undefined || result.isError === true) {
      throw new Error(`${tool}: ${text}`);
    }
    return (result.structuredContent ?? JSON.parse(text)) as T;
  }
}
