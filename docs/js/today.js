import { t, LOCALE } from "../i18n.js?v=28";
import { favFirst, hasFav, star } from "./favorites.js?v=28";
import { teamLink } from "./team.js?v=28";
import { calendarBlock } from "./calendar.js?v=28";
import { bar, formPill, hitBadge, hitTitle } from "./football.js?v=28";
import { nbaPriceTags, priceTags } from "./prices.js?v=28";
import { bar2 } from "./nba.js?v=28";
import { LEAGUES, LEAGUE_SHORT, LINE25, OUTCOME_LABEL, COMP_NAMES, SOURCES, esc, formatTipoff, isUS, joinAnd, pct, pp, readPref, savePref, state } from "./util.js?v=28";
import { nextNotice } from "./next.js?v=28";
import { matchTypeTag } from "./style.js?v=28";
import { statusBadge } from "./vm.js?v=28";

// ------------------------------------------------------------------ resumen de cabecera

export function renderSummary() {
  const el = document.getElementById("resumen");
  const all = SOURCES.flatMap((c) => state.data[c]?.matches ?? []);
  if (!el || !all.length) return;
  const flagged = all.filter((m) => m.flag).length;
  const per = SOURCES.filter((c) => state.data[c]?.matches?.length)
    .map((c) => `${state.data[c].matches.length} ${COMP_NAMES[c]}`).join(", ");
  el.innerHTML = `
    <li>${t("sum.toPlay", all.length, esc(per))}</li>
    <li class="marcados">${t("sum.flagged", flagged)}</li>`;
}

// ------------------------------------------------------------------ hoy

export const COMP_SHORT = { ...LEAGUE_SHORT, NBA: "NBA", NFL: "NFL" };
export const TODAY_WINDOWS = [[24, () => "24 h"], [48, () => "48 h"], [168, () => t("today.days7")]];
export const IN_PLAY_MS = { ...Object.fromEntries(Object.keys(LEAGUES).map((c) => [c, 2 * 3600e3])), NBA: 2.5 * 3600e3, NFL: 3.5 * 3600e3 }; // tras el inicio sigue en la lista

// football-data da la hora del Reino Unido; se pasa a un instante real para ordenar y mostrarla en tu zona.
export function londonToDate(date, time) {
  const [y, mo, d] = date.split("-").map(Number);
  const [h, mi] = (time || "12:00").split(":").map(Number);
  const guess = Date.UTC(y, mo - 1, d, h, mi);
  const parts = Object.fromEntries(new Intl.DateTimeFormat("en-GB", {
    timeZone: "Europe/London", hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit" }).formatToParts(new Date(guess)).map((p) => [p.type, p.value]));
  const asLondon = Date.UTC(+parts.year, +parts.month - 1, +parts.day, +parts.hour, +parts.minute);
  return new Date(guess - (asLondon - guess));
}

export function kickoff(code, m) {
  if (isUS(code)) {
    return { at: m.tipoff ? new Date(m.tipoff) : new Date(`${m.date}T19:00:00-05:00`), hasTime: !!m.tipoff };
  }
  return { at: londonToDate(m.date, m.time), hasTime: !!m.time };
}

// Fila de la matriz de valor (más/menos 2,5 en fútbol, ganador en la NBA) del mismo partido.
export function vmEntry(code, m) {
  const rows = code === "NBA" ? state.vm?.nba?.moneyline : state.vm?.leagues?.[code]?.goals;
  return (rows || []).find((r) => r.date === m.date && r.home === m.home && r.away === m.away) ?? null;
}

// La misma fila solo si la matriz marca el partido (VALOR o REVISAR): es lo que lo hace «destacado» en Hoy
// y lo que resalta su tarjeta en la pestaña de la liga o de la NBA.
export function vmHot(code, m) {
  const vm = vmEntry(code, m);
  return vm && (vm.status === "VALOR" || vm.status === "REVISAR") ? vm : null;
}

export function vmTag(code, m, vm) {
  const what = vm.market === "moneyline" || code === "NBA"
    ? t("today.wins", nick(code, m[vm.pick])) : t("today.over", t("vm.side")[vm.pick].toLowerCase(), LINE25());
  return `${statusBadge(vm.status)} <span class="small">${esc(what)}${vm.p_model?.[vm.pick] != null ? ` · ${pct(vm.p_model[vm.pick])}` : ""}</span>`;
}

// Enlace «Detalle»: #<competición>/<fecha>/<local> abre la pestaña en la tarjeta de ese partido (app.js).
export const matchHref = (code, m) => `#${code}/${m.date}/${encodeURIComponent(m.home)}`;
export const matchKey = (m) => `${m.date}/${m.home}`;

export const nick = (code, team) => (isUS(code) ? team.split(" ").slice(-1)[0] : team);

export function injuryCount(list) {
  const out = (list || []).filter((p) => ["Out", "Suspended", "Injured Reserve"].includes(p.status)).length;
  return { out, doubt: (list || []).length - out };
}

// Etiquetas de lo que merece la pena mirar en un partido. Si devuelve alguna "hot", el partido es destacado.
export function todayTags(it) {
  const { code, m } = it;
  const vm = vmHot(code, m);
  const tags = [];
  if (m.flag) {
    const side = isUS(code) ? nick(code, m[m.flag]) : OUTCOME_LABEL[m.flag];
    tags.push({ hot: false, html: `<span class="badge" title="${esc(m.hit_prob != null ? hitTitle(m) : t("today.badgeTitle"))}">${esc(hitBadge(m, side))}</span>` });
  }
  if (vm) tags.push({ hot: true, html: vmTag(code, m, vm) });
  const low = code === "NBA" ? nbaPriceTags(m) : isUS(code) ? [] : priceTags(code, m);
  tags.push(...low.map((html) => ({ hot: false, html })));
  if (m.injuries) {
    const h = injuryCount(m.injuries.home), a = injuryCount(m.injuries.away);
    const out = h.out + a.out;
    // En la NBA casi todos los equipos tienen 3+ bajas (contratos dobles, lesiones largas): solo destaca en fútbol.
    const many = !isUS(code) && Math.max(h.out, a.out) >= 3;
    if (out || h.doubt + a.doubt) {
      const title = t("today.injTitle", m.home, h, m.away, a);
      tags.push({ hot: many, html: `<span class="tag${many ? " tag-warn" : ""}" title="${esc(title)}">${t("today.inj", h.out, a.out)}${
        h.doubt + a.doubt ? ` <span class="muted">${t("today.doubts", h.doubt + a.doubt)}</span>` : ""}</span>` });
    }
  }
  if (code === "NBA") {
    const b2b = [m.model.b2b_home && m.home, m.model.b2b_away && m.away].filter(Boolean).map((tm) => nick(code, tm));
    if (b2b.length) tags.push({ hot: false, html: `<span class="tag" title="${esc(t("today.b2bTitle"))}">Back-to-back: ${esc(b2b.join(", "))}</span>` });
  } else if (code === "NFL") {
    const bye = ["home", "away"].filter((k) => m.bye[k]).map((k) => nick(code, m[k]));
    if (bye.length) tags.push({ hot: false, html: `<span class="tag" title="${esc(t("nfl.byeTitle"))}">${t("nfl.bye")}: ${esc(bye.join(", "))}</span>` });
  } else if (m.model.over25 != null) {
    tags.push({ hot: false, html: `<span class="tag">${t("today.over25", LINE25(), pct(m.model.over25))}</span>` });
  }
  const style = matchTypeTag(code, m);
  if (style) tags.push({ hot: false, html: style });
  return tags;
}

export function todayRow(it) {
  const { code, m, at, hasTime, started, tags } = it;
  const hot = tags.some((tg) => tg.hot);
  const fair = (m.pinnacle ?? m.market ?? m.bet365)?.fair_prob;
  const house = code === "NBA" ? "Pinnacle*" : code === "NFL" ? `${t("market")}*` : "Bet365*";
  const draw = isUS(code) ? bar2 : bar;
  const time = hasTime ? at.toLocaleTimeString(LOCALE(), { hour: "2-digit", minute: "2-digit" }) : "–";
  const form = (k) => m.form?.[k]?.matches?.length
    ? `<span class="pills">${m.form[k].matches.map(formPill).join("")}</span>` : "";
  const formLine = m.form && (m.form.home || m.form.away)
    ? `<div class="t-form"><span>${form("home")}</span><span class="muted small">${t("form.short")}</span><span>${form("away")}</span></div>` : "";
  return `
    <article class="t-row${hot ? " flagged" : ""}${hasFav(code, m) ? " fav-match" : ""}">
      <div class="t-when">
        <b>${esc(time)}</b>
        <span class="comp comp-${code}">${COMP_SHORT[code]}</span>
        ${started ? `<span class="live">${t("today.started")}</span>` : ""}
      </div>
      <div class="t-main">
        <div class="t-teams"><span>${star(code, m.home)}${teamLink(code, m.home, nick(code, m.home))}</span><span class="vs">vs</span><span>${teamLink(code, m.away, nick(code, m.away))}${star(code, m.away)}</span></div>
        <div class="prob-row"><span class="label">${isUS(code) && !m.model.elo_only ? "Elo" : t("model")}</span>${draw(m.model)}</div>
        ${fair ? `<div class="prob-row"><span class="label">${house}</span>${draw(fair)}</div>` : ""}
        ${formLine}
        ${tags.length ? `<div class="t-tags">${tags.map((tg) => tg.html).join("")}</div>` : ""}
      </div>
      <a class="t-more" href="${esc(matchHref(code, m))}" aria-label="${esc(t("today.moreLabel", `${m.home} – ${m.away}`, COMP_SHORT[code]))}">${t("today.more")}</a>
    </article>`;
}

export function dayLabel(d, now) {
  const key = (x) => x.toLocaleDateString("en-CA");
  const tomorrow = new Date(now); tomorrow.setDate(now.getDate() + 1);
  const txt = d.toLocaleDateString(LOCALE(), { weekday: "long", day: "numeric", month: "long" });
  if (key(d) === key(now)) return `${t("today.today")} · ${txt}`;
  if (key(d) === key(tomorrow)) return `${t("today.tomorrow")} · ${txt}`;
  return txt.charAt(0).toUpperCase() + txt.slice(1);
}

export function renderToday() {
  const el = document.getElementById("view-hoy");
  const now = new Date();
  const missing = SOURCES.filter((c) => !state.data[c]);
  const all = SOURCES.flatMap((code) => (state.data[code]?.matches ?? []).map((m) => {
    const { at, hasTime } = kickoff(code, m);
    const it = { code, m, at, hasTime, started: at <= now };
    it.tags = todayTags(it);
    return it;
  })).filter((it) => it.at.getTime() > now.getTime() - IN_PLAY_MS[it.code]).sort((a, b) => a.at - b.at);

  const limit = now.getTime() + state.todayHours * 3600e3;
  const inWindow = all.filter((it) => it.at.getTime() <= limit);
  const highlighted = inWindow.filter((it) => it.tags.some((tg) => tg.hot));
  const favs = inWindow.filter((it) => hasFav(it.code, it.m));
  const onlyFav = readPref("todayOnlyFav") === "1";
  const shown = (state.todayOnlyHighlights ? highlighted : inWindow).filter((it) => !onlyFav || hasFav(it.code, it.m));

  const groups = [];
  shown.forEach((it) => {
    const label = dayLabel(it.at, now);
    if (groups.at(-1)?.label !== label) groups.push({ label, items: [] });
    groups.at(-1).items.push(it);
  });
  // Dentro de cada día, los partidos de «Mis equipos» primero.
  groups.forEach((g) => { g.items = favFirst(g.items, (it) => it.code, (it) => it.m); });

  const next = all.find((it) => it.at.getTime() > limit);
  const empty = inWindow.length
    ? `<p class="empty">${t("today.noHighlights", esc(windowLabel()))}
        <button class="link" data-today-all>${t("today.seeAll", inWindow.length)}</button></p>`
    : `<p class="empty">${t("today.noMatches", esc(windowLabel()))}${next
        ? ` ${t("today.next", `${esc(next.m.home)} – ${esc(next.m.away)}`, COMP_SHORT[next.code], esc(formatTipoff(next.at.toISOString())))}` : ""}
        ${state.todayHours < 168 ? `<button class="link" data-hours="168">${t("today.see7")}</button>` : ""}</p>`;

  el.innerHTML = `
    <h2>${t("today.title")}</h2>
    ${missing.length ? `<p class="nota small">${t("today.missing", esc(joinAnd(missing.map((c) => COMP_SHORT[c]))))}</p>` : ""}
    ${nextNotice()}
    <div class="t-controls">
      <div class="segmented" role="group" aria-label="${esc(t("today.windowLabel"))}">
        ${TODAY_WINDOWS.map(([h, l]) => `<button data-hours="${h}" aria-pressed="${h === state.todayHours}">${l()}</button>`).join("")}
      </div>
      <div class="segmented" role="group" aria-label="${esc(t("today.whichLabel"))}">
        <button data-only="0" aria-pressed="${!state.todayOnlyHighlights}">${t("today.all")} <span class="n">${inWindow.length}</span></button>
        <button data-only="1" aria-pressed="${state.todayOnlyHighlights}">${t("today.highlights")} <span class="n">${highlighted.length}</span></button>
      </div>
      <div class="segmented" role="group">
        <button data-only-fav aria-pressed="${onlyFav}" title="${esc(t("fav.help"))}">★ ${t("filter.fav")} <span class="n">${favs.length}</span></button>
      </div>
    </div>
    <div class="legend">
      <span><i style="background:var(--home)"></i>${t("legend.home")}</span>
      <span><i style="background:var(--draw)"></i>${t("legend.draw")}</span>
      <span><i style="background:var(--away)"></i>${t("legend.away")}</span>
      <span>${t("legend.house")}</span>
      <span>${t("legend.localTime")}</span>
    </div>
    ${groups.length ? groups.map((g) => `<h3 class="t-day">${esc(g.label)}</h3>
      <div class="t-list">${g.items.map(todayRow).join("")}</div>`).join("") : empty}
    <p class="muted small">${t("today.note")}</p>
    ${calendarBlock("all")}`;

  el.querySelectorAll("[data-hours]").forEach((b) => b.addEventListener("click", () => {
    state.todayHours = Number(b.dataset.hours); savePref("todayHours", b.dataset.hours); renderToday();
  }));
  el.querySelectorAll("[data-only]").forEach((b) => b.addEventListener("click", () => {
    state.todayOnlyHighlights = b.dataset.only === "1"; savePref("todayOnlyHighlights", b.dataset.only); renderToday();
  }));
  el.querySelector("[data-only-fav]")?.addEventListener("click", () => {
    savePref("todayOnlyFav", onlyFav ? "0" : "1"); renderToday();
  });
  el.querySelector("[data-today-all]")?.addEventListener("click", () => {
    state.todayOnlyHighlights = false; savePref("todayOnlyHighlights", "0"); renderToday();
  });
}

export function windowLabel() {
  return state.todayHours >= 168 ? t("today.days7") : t("today.hours", state.todayHours);
}
