import { NextResponse } from 'next/server';

import { teamFromUid } from '@/lib/selected-team';
import { CLUB_UID_RE, TEAM_COOKIE } from '@/lib/team-cookie';

/** Último paso del selector: fija el club en el servidor y abre Gráficos. Es una navegación completa
 * (no del router del navegador), así ninguna página guardada del club anterior se reusa. */
export async function GET(request: Request) {
  const uid = new URL(request.url).searchParams.get('equipo') ?? '';
  if (!CLUB_UID_RE.test(uid)) return new NextResponse('Dirección inválida', { status: 404 });
  const team = await teamFromUid(uid);
  const response = new NextResponse(null, {
    status: 307,
    headers: { Location: '/graficos', 'Cache-Control': 'no-store' },
  });
  response.cookies.set(TEAM_COOKIE, team.uid, { path: '/', maxAge: 31_536_000, sameSite: 'lax' });
  return response;
}
