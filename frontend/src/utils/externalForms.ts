export type ExternalFormProvider = 'google' | 'microsoft' | null

const PROVIDER_LABELS: Record<string, string> = {
  google: 'Google Forms',
  microsoft: 'Microsoft Forms',
}

export function externalFormLabel(provider: ExternalFormProvider): string {
  return provider ? PROVIDER_LABELS[provider] ?? 'External form' : 'External form'
}

export function validateExternalFormUrl(
  value: string,
  provider?: ExternalFormProvider,
): string | null {
  const url = value.trim()
  if (!url) return 'Enter the published form link.'
  let parsed: URL
  try {
    parsed = new URL(url)
  } catch {
    return 'Enter a full https link to the published form.'
  }
  if (!['http:', 'https:'].includes(parsed.protocol)) {
    return 'Use a full https link to the published form.'
  }
  const host = parsed.hostname.toLowerCase().trim()
  const detected = (host === 'docs.google.com' || host === 'www.docs.google.com' || host.endsWith('.docs.google.com') || host === 'forms.gle' || host.endsWith('.forms.gle'))
    ? 'google'
    : (host === 'forms.office.com' || host === 'www.forms.office.com' || host.endsWith('.forms.office.com') || host === 'forms.cloud.microsoft' || (host.endsWith('.office.com') && host.includes('forms')))
      ? 'microsoft'
      : null
  if (!detected) {
    return 'Only published Google Forms and Microsoft Forms links are supported.'
  }
  if (provider && provider !== detected) {
    return 'The form link does not match the selected provider.'
  }
  const path = parsed.pathname.toLowerCase()
  if (detected === 'google') {
    const isShort = host === 'forms.gle' || host.endsWith('.forms.gle')
    if (!isShort && !path.includes('/forms/')) {
      return 'Enter a valid Google Forms link (for example the published /viewform link).'
    }
    if (isShort && !parsed.pathname.replace(/^\/+|\/+$/g, '')) {
      return 'Enter a valid Google Forms short link.'
    }
  }
  if (detected === 'microsoft' && !parsed.pathname.replace(/^\/+|\/+$/g, '')) {
    return 'Enter a valid Microsoft Forms link.'
  }
  return null
}
