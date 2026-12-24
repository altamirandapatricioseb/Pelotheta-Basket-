import { NextResponse } from 'next/server';

import { teamFromUid } from '@/lib/selected-team';
import { CLUB_UID_RE, TEAM_COOKIE } from '@/lib/team-cookie';

/** /club/<uid>: elige el club (la cookie del selector) y abre Equipo, la misma interfaz de todos los clubes. */
export async function GET(request: Request, { params }: { params: Promise<{ uid: string }> }) {
  const { uid } = await params;
  if (!CLUB_UID_RE.test(uid)) return new NextResponse('Dirección inválida', { status: 404 });
  const team = await teamFromUid(uid);
  // 307 y sin caché: una redirección permanente no volvería a fijar el club.
  const response = NextResponse.redirect(new URL('/equipo', request.url), 307);
  response.headers.set('Cache-Control', 'no-store');
  response.cookies.set(TEAM_COOKIE, team.uid, { path: '/', maxAge: 31_536_000, sameSite: 'lax' });
  return response;
}
