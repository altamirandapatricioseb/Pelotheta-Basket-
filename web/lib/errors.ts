// Códigos de error estables (como en fútbol). Cada uno tiene su explicación pública en /soporte.

export const ERRORS = {
  'PEL-DB-001': {
    title: 'Los datos no responden',
    hint: 'Puede estar pausada la base por inactividad. Probá de nuevo en unos minutos.',
    causes: [
      'El proyecto gratuito de la base se pausa tras días sin actividad.',
      'El archivo abierto de Hugging Face, de donde salen los demás clubes, no respondió.',
    ],
    fix: ['Esperar unos minutos y recargar.', 'Ver /api/health: si dice «caida», el problema es de la base.'],
  },
  'PEL-NF-404': {
    title: 'No existe esa página o ese dato',
    hint: 'Puede ser un enlace viejo o un jugador que ya no está en el plantel.',
    causes: ['Un jugador que dejó el plantel.', 'Parámetros de la dirección que no son válidos.'],
    fix: ['Volver al inicio y navegar desde ahí.'],
  },
} as const;
