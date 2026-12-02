import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { fileURLToPath } from "node:url";

/** Адреса веба тестового стека: порт задає scripts/ci.sh e2e (JOBOFFER_WEB_PORT). */
export function webUrl(): string {
  return `http://localhost:${required("JOBOFFER_WEB_PORT")}`;
}

function required(name: string): string {
  const value = process.env[name];
  if (value === undefined || value === "") {
    throw new Error(`${name} не задано: запускай через scripts/ci.sh e2e`);
  }
  return value;
}

const repo = fileURLToPath(new URL("../..", import.meta.url));
const COMPOSE = ["compose", "--env-file", "/dev/null", "-p", "joboffer-e2e", "-f", "infra/compose.yaml", "-f", "infra/compose.e2e.yaml"];

function compose(args: string[], input?: string): string {
  return execFileSync("docker", [...COMPOSE, ...args], { cwd: repo, input, encoding: "utf8", stdio: ["pipe", "pipe", "pipe"] });
}

export const PASSWORD = "E2e-Passw0rd-123";

export interface TestUser {
  email: string;
  name: string;
  password: string;
}

/** Користувач, створений командою оператора (`bootstrap.create_user`) у контейнері app: так само, як на справжньому стеку. */
export function createUser(label: string): TestUser {
  const user = { email: `${label}-${randomUUID().slice(0, 8)}@example.com`, name: `Тестер ${label}`, password: PASSWORD };
  compose(["exec", "-T", "app", "python", "-m", "bootstrap.create_user", "--email", user.email, "--name", user.name], `${PASSWORD}\n${PASSWORD}\n`);
  return user;
}

/** SQL у Postgres стека. Лише для даних, яких у стеку нізвідки взяти без зовнішніх сервісів (листи Gmail). */
export function sql(statement: string): string {
  return compose(["exec", "-T", "postgres", "psql", "-U", "joboffer", "-d", "joboffer", "-v", "ON_ERROR_STOP=1", "-At", "-c", statement]).trim();
}
