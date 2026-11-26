import "server-only";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { AREAS } from "./areas";
import { claims } from "./auth-core";
import { OrgError, org } from "./org";

/** The eventAfrik team's side of the API: its own session (auth `admin` app, authenticator code), never the organizer's. */
export const teamToken = async () => (await cookies()).get(AREAS.team.at)?.value;

export async function requireTeam(allowPasswordChange = false) {
  const token = await teamToken();
  const c = claims(token);
  if (!c) redirect("/equipe/connexion");
  if (c.mcp && !allowPasswordChange) redirect("/equipe/mot-de-passe");
  return { ...c, token: token! };
}

export async function teamGet<T>(path: string): Promise<T> {
  const { token } = await requireTeam();
  try {
    return await org<T>(path, { token });
  } catch (e) {
    if (e instanceof OrgError && (e.status === 401 || e.status === 403)) redirect("/equipe/connexion?refus=1");
    throw e;
  }
}
