import { Link } from "react-router";
import { useEffect, useState, type ReactNode } from "react";

import { madridTime } from "../../domain/mail";
import { minutesLeft, type TelegramState } from "../../domain/notifications";
import { Button } from "../components/button";
import { Checkbox } from "../components/checkbox";
import { AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogTitle } from "../components/alert-dialog";
import { usePageTitle } from "../lib/usePageTitle";
import { useCopy } from "../mail/useCopy";
import { PageHeading } from "../pages/PageHeading";
import { useNotifications, type ActionResult } from "./NotificationsProvider";
import { NOT_CONFIGURED, problemText } from "./texts";

const PANEL = "flex flex-col gap-4 rounded-xl border border-border bg-card p-5";
const ALERT = "rounded-lg bg-status-danger px-3 py-2 text-caption font-medium text-status-danger-foreground";
const HINT = "text-caption text-muted-foreground";

function Failure({ message }: { message: string | null }) {
  return message === null ? null : (
    <p role="alert" className={ALERT}>
      {message}
    </p>
  );
}

/** Дія з кнопки: поки триває, кнопки вимкнені (другий клік не створює другого запиту); помилка лишається біля дії. */
function useAction() {
  const [pending, setPending] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  async function run(action: () => Promise<ActionResult>): Promise<boolean> {
    setPending(true);
    setFailure(null);
    const result = await action();
    setPending(false);
    if (!result.ok) {
      setFailure(result.message);
    }
    return result.ok;
  }
  return { pending, failure, run, clear: () => setFailure(null) };
}

function NotConnected() {
  const { connect } = useNotifications();
  const { pending, failure, run } = useAction();
  return (
    <>
      <p className="text-nav font-medium">Telegram не підключено.</p>
      <p className={HINT}>Підключи бота, щоб отримувати в Telegram нагадування про відгуки на подані вакансії.</p>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="button" loading={pending} onClick={() => void run(connect)}>
          Підключити Telegram
        </Button>
        <Failure message={failure} />
      </div>
    </>
  );
}

/** Хвилини до кінця коду; оновлюється щосекунди, щоб прострочення було видно одразу. */
function useMinutesLeft(expiresAt: string): number {
  const [minutes, setMinutes] = useState(() => minutesLeft(expiresAt, Date.now()));
  useEffect(() => {
    const tick = () => setMinutes(minutesLeft(expiresAt, Date.now()));
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [expiresAt]);
  return minutes;
}

function Pending({ expiresAt }: { expiresAt: string }) {
  const { link: issued, connect, check } = useNotifications();
  const { pending, failure, run } = useAction();
  const { message, copy } = useCopy();
  const [note, setNote] = useState("");
  const minutes = useMinutesLeft(expiresAt);
  // Код видно лише тому, хто його створив у цьому візиті, і лише поки він той самий, що на сервері.
  const link = issued !== null && issued.expiresAt === expiresAt ? issued : null;
  const expired = minutes === 0;

  async function verify() {
    setNote("");
    if (await run(check)) {
      setNote("Поки не підтверджено. Відкрий посилання в Telegram і натисни Start.");
    }
  }

  return (
    <>
      <p className="text-nav font-medium">Очікуємо підтвердження в Telegram.</p>
      {expired ? (
        <p className="text-nav">Код прострочено. Створи новий.</p>
      ) : (
        <>
          {link === null ? (
            <p className="text-nav">Посилання вже не показати. Створи новий код.</p>
          ) : (
            <div className="flex flex-col gap-2">
              <p className="text-nav">Відкрий посилання в Telegram і натисни Start.</p>
              <div className="flex flex-wrap items-center gap-3">
                <a
                  href={link.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex h-10 items-center rounded-lg bg-primary px-4 text-nav font-medium text-primary-foreground hover:bg-primary-hover pointer-coarse:h-11"
                >
                  Відкрити Telegram
                </a>
                <Button type="button" variant="secondary" onClick={() => void copy(link.url, "Посилання скопійовано.", "Не вдалося скопіювати — виділи посилання вручну.")}>
                  Копіювати посилання
                </Button>
              </div>
              <code className="rounded-md bg-muted px-3 py-1.5 text-caption [overflow-wrap:anywhere]">{link.url}</code>
              <p role="status" className={`${HINT} empty:hidden`}>
                {message}
              </p>
            </div>
          )}
          <p className={HINT}>{`Діє до ${madridTime(expiresAt)} (Мадрид)`}</p>
          <p role="timer" className={HINT}>{`Залишилось ${minutes} хв`}</p>
        </>
      )}
      <p role="status" className="text-caption font-medium empty:hidden">
        {note}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="button" variant="secondary" disabled={pending} onClick={() => void verify()}>
          Перевірити
        </Button>
        <Button type="button" variant="secondary" disabled={pending} onClick={() => void run(connect)}>
          Створити новий код
        </Button>
        <Failure message={failure} />
      </div>
    </>
  );
}

function DisconnectDialog() {
  const { disconnect } = useNotifications();
  const { pending, failure, run, clear } = useAction();
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button
        type="button"
        variant="secondary"
        onClick={() => {
          clear();
          setOpen(true);
        }}
      >
        Відключити
      </Button>
      <AlertDialog open={open} onOpenChange={setOpen}>
        <AlertDialogContent>
          <div className="flex flex-col gap-4">
            <div>
              <AlertDialogTitle>Відключити Telegram?</AlertDialogTitle>
              <AlertDialogDescription>Нагадування перестануть надходити. Підключити знову можна будь-коли.</AlertDialogDescription>
            </div>
            <Failure message={failure} />
            <div className="flex flex-wrap justify-end gap-2">
              <AlertDialogCancel asChild>
                <Button type="button" variant="secondary">
                  Скасувати
                </Button>
              </AlertDialogCancel>
              <Button type="button" variant="destructive" disabled={pending} onClick={() => void run(disconnect)}>
                Відключити
              </Button>
            </div>
          </div>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}

function Connected({ state }: { state: TelegramState }) {
  const { setFollowups } = useNotifications();
  const { pending, failure, run } = useAction();
  return (
    <>
      <p className="text-nav font-medium">{state.username === null ? "Підключено" : `Підключено: @${state.username}`}</p>
      <div className="flex flex-col gap-1">
        <div className="flex min-h-10 items-center gap-2 pointer-coarse:min-h-11">
          <Checkbox
            id="telegram-followups"
            checked={state.followupsEnabled}
            disabled={pending}
            onCheckedChange={(checked) => void run(() => setFollowups(checked === true))}
          />
          <label htmlFor="telegram-followups" className="text-nav">
            Нагадування про відгуки в Telegram
          </label>
        </div>
        <Failure message={failure} />
      </div>
      <div>
        <DisconnectDialog />
      </div>
    </>
  );
}

function View({ state }: { state: TelegramState }) {
  if (state.status === "connected") {
    return <Connected state={state} />;
  }
  if (!state.botConfigured) {
    return <p className="text-nav">{NOT_CONFIGURED}</p>;
  }
  // Для «очікуємо» сервер завжди віддає строк коду.
  return state.status === "pending" ? <Pending expiresAt={state.expiresAt as string} /> : <NotConnected />;
}

function Body(): ReactNode {
  const { load, reload } = useNotifications();
  if (load.status === "ready") {
    return (
      <section aria-label="Telegram" className={PANEL}>
        <View state={load.state} />
      </section>
    );
  }
  if (load.status === "loading") {
    return (
      <p role="status" aria-label="Завантажуємо сповіщення…" className="text-caption text-muted-foreground">
        Завантажуємо сповіщення…
      </p>
    );
  }
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-xl border border-border bg-status-danger p-4 text-status-danger-foreground">
      <p className="text-nav font-medium">{problemText(load.problem, "побачити сповіщення", "Не вдалося завантажити сповіщення.")}</p>
      {load.problem === "unauthorized" ? null : (
        <Button variant="secondary" onClick={reload}>
          Спробувати ще раз
        </Button>
      )}
    </div>
  );
}

/** `/profile/notifications`: підключення Telegram для нагадувань про відгуки. */
export function NotificationsSection() {
  usePageTitle("Сповіщення");
  return (
    <>
      <PageHeading title="Сповіщення" subtitle="Профіль / Сповіщення" />
      <Link to="/profile" className="mb-4 inline-flex h-10 items-center rounded-lg border border-border bg-card px-3 text-nav font-medium pointer-coarse:h-11">
        ← Огляд профілю
      </Link>
      <Body />
    </>
  );
}
