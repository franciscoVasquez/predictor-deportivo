// Ficha de equipo (#team/<competición>/<equipo>): se abre desde cualquier nombre de equipo.
import { esc } from "./util.js?v=12";

export const teamHref = (code, team) => `#team/${code}/${encodeURIComponent(team)}`;
export const teamLink = (code, team, label = team) =>
  `<a class="team-link" href="${teamHref(code, team)}">${esc(label)}</a>`;
