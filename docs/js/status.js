import { t, LOCALE } from "../i18n.js?v=12";
import { esc, int, state } from "./util.js?v=12";

// ------------------------------------------------------------------ estado de las fuentes (pie)

// Mismos niveles que src/predictor/source_status.py: rojo sin descarga correcta en alert_hours, ámbar si la
// última consulta falló, la fuente va con retraso (lag) o pasan warn_hours. Se calcula con la hora del navegador, así envejece solo.
export function sourceLevel(s, warn, alert) {
  if (!s.last_success) return "red";
  const hours = (Date.now() - new Date(s.last_success)) / 36e5;
  if (hours >= alert) return "red";
  return !s.ok || s.lag || hours >= warn ? "amber" : "green";
}

export function timeAgo(iso) {
  const mins = Math.round((new Date(iso) - Date.now()) / 6e4);
  const rtf = new Intl.RelativeTimeFormat(LOCALE(), { numeric: "auto" });
  if (Math.abs(mins) < 60) return rtf.format(mins, "minute");
  const hours = Math.round(mins / 60);
  return Math.abs(hours) < 48 ? rtf.format(hours, "hour") : rtf.format(Math.round(hours / 24), "day");
}

export function renderStatus() {
  const el = document.getElementById("source-status");
  const st = state.status;
  if (!st?.sources || !Object.keys(st.sources).length) { el.hidden = true; return; }
  const items = Object.entries(st.sources).map(([key, s]) => ({ key, s, lvl: sourceLevel(s, st.warn_hours, st.alert_hours) }));
  const bad = items.filter((i) => i.lvl !== "green").length;
  const li = ({ key, s, lvl }) => {
    const detail = [
      s.last_success ? t("status.lastOk", timeAgo(s.last_success)) : t("status.never"),
      !s.ok && s.error ? t("status.lastFailed", s.error) : null,
      s.lag ? t("status.lag", s.lag) : null,
    ].filter(Boolean).join(" · ");
    const ago = s.last_success ? timeAgo(s.last_success) : "–";
    return `<li class="src-${lvl}" title="${esc(detail)}"><span class="dot" aria-hidden="true"></span>` +
      `<span class="src-name">${esc(t("status.names")[key] ?? s.name)}</span> <span class="muted">${lvl === "green" ? esc(ago) : `${t("status.level")[lvl]} · ${esc(ago)}`}</span>` +
      `${s.info?.credits_remaining != null ? ` <span class="muted">· ${t("status.credits", int(s.info.credits_remaining))}</span>` : ""}` +
      `<span class="sr-only">. ${esc(detail)}</span></li>`;
  };
  el.innerHTML = `<details${bad ? " open" : ""}><summary><span class="dot src-${bad ? (items.some((i) => i.lvl === "red") ? "red" : "amber") : "green"}" aria-hidden="true"></span>` +
    `${t("status.title")}: ${bad ? t("status.issues", bad) : t("status.allOk")}</summary>` +
    `<ul>${items.map(li).join("")}</ul><p class="muted small">${t("status.help", st.warn_hours, st.alert_hours)}</p></details>`;
  el.hidden = false;
}
