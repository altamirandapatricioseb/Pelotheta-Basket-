import Link from 'next/link';
import type { Metadata } from 'next';
import { Montserrat, Noto_Sans } from 'next/font/google';
import { cookies } from 'next/headers';

import { SystemMark, TeamMark } from '@/components/header/brand-marks';
import { SeasonPicker } from '@/components/header/season-picker';
import { SiteHeader } from '@/components/header/site-header';
import { MotionProvider } from '@/components/motion-provider';
import { siteDescription, SYSTEM_NAME } from '@/config/brand';
import { SEASON, seasonLabel } from '@/lib/season';
import { shownSeason } from '@/lib/selected-season';
import { getSelectedTeam } from '@/lib/selected-team';
import { THEME_COOKIE } from '@/lib/theme';

import './globals.css';

// next/font descarga las fuentes en el build y las sirve desde el propio sitio:
// no hay requests a Google desde el navegador del visitante (privacidad y CSP 'self').
const montserrat = Montserrat({
  subsets: ['latin'],
  weight: ['400', '500', '600', '700', '800'],
  variable: '--font-montserrat',
  display: 'swap',
});

// Respaldo solo para letras griegas (Θ del nombre, α, β y λ de las métricas).
const greek = Noto_Sans({
  subsets: ['greek'],
  weight: ['400', '700', '800'],
  variable: '--font-greek',
  display: 'swap',
});

// Render dinámico en todas las páginas: lo exige el nonce de la CSP, que cambia en cada
// request. Los datos igual se cachean 6 horas (ver lib/supabase/server.ts).
export const dynamic = 'force-dynamic';

export async function generateMetadata(): Promise<Metadata> {
  const team = await getSelectedTeam();
  return {
    // Siempre el mismo título en la pestaña, en todas las páginas (pedido del dueño).
    title: SYSTEM_NAME,
    description: siteDescription(team.name),
    robots: { index: true, follow: true },
  };
}

export default async function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  // Tema elegido con el botón del header; sin cookie, manda la preferencia del sistema.
  const saved = (await cookies()).get(THEME_COOKIE)?.value;
  const theme = saved === 'dark' || saved === 'light' ? saved : undefined;
  const team = await getSelectedTeam();
  const { seasons, shown, past } = await shownSeason(team.league);
  return (
    <html lang="es-AR" className={`${montserrat.variable} ${greek.variable}`} data-theme={theme}>
      <body className="antialiased">
        <a href="#contenido" className="skip-link">
          Saltar al contenido
        </a>
        <MotionProvider>
          <SiteHeader
            teamMark={<TeamMark name={team.name} />}
            systemMark={<SystemMark />}
            past={past}
            notice={
              shown !== undefined && shown < SEASON
                ? `Datos de la temporada ${seasonLabel(team.league, shown)}${past ? '' : ', la última publicada de esta liga'}. No es la temporada en curso.`
                : null
            }
            seasonPicker={
              shown === undefined ? null : <SeasonPicker league={team.league} seasons={seasons} selected={shown} />
            }
          />
          <main id="contenido" className="page" tabIndex={-1}>
            {children}
          </main>
        </MotionProvider>
        <footer className="page pt-0 pb-10 text-sm text-muted">
          Proyecto de portfolio sin fines comerciales. Datos:{' '}
          {team.isBoca
            ? 'Liga Nacional de Básquet (laliganacional.com.ar)'
            : 'FIBA LiveStats (Genius Sports), NBB (lnb.com.br) y Wikipedia'}
          , solo estadísticas derivadas.{' '}
          <Link href="/privacidad" className="focus-ring underline">
            Privacidad
          </Link>{' '}
          ·{' '}
          <Link href="/actualizar" className="focus-ring underline">
            Estado de los datos
          </Link>{' '}
          ·{' '}
          <Link href="/club" prefetch={false} className="focus-ring underline">
            Clubes
          </Link>{' '}
          ·{' '}
          <Link href="/soporte" className="focus-ring underline">
            Soporte
          </Link>{' '}
          ·{' '}
          <Link href="/api-docs" className="focus-ring underline">
            API
          </Link>{' '}
          ·{' '}
          <a href="/api/health" className="focus-ring underline">
            Salud
          </a>
        </footer>
      </body>
    </html>
  );
}
