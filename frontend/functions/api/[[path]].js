/**
 * Repassa /api para a API, para telas e API ficarem no mesmo endereço.
 * Variáveis no painel da Cloudflare: API_ORIGIN (endereço da API) e PROXY_SECRET (o mesmo da API).
 */
export async function onRequest({ request, env }) {
  if (!env.API_ORIGIN || !env.PROXY_SECRET) {
    return Response.json({ detail: 'sistema em configuração' }, { status: 503 })
  }
  const { pathname, search } = new URL(request.url)
  const headers = new Headers(request.headers)
  // `set` descarta o que o visitante tiver enviado com estes nomes.
  headers.set('X-Proxy-Secret', env.PROXY_SECRET)
  headers.set('X-Client-IP', request.headers.get('CF-Connecting-IP') ?? '')
  try {
    return await fetch(new URL(pathname + search, env.API_ORIGIN), {
      method: request.method,
      headers,
      // Corpo inteiro, e não em fluxo: com fluxo, uma resposta 401 pode virar falha de rede.
      body: ['GET', 'HEAD'].includes(request.method) ? undefined : await request.arrayBuffer(),
      redirect: 'manual',
    })
  } catch {
    return Response.json({ detail: 'sistema indisponível no momento; tente de novo' }, { status: 502 })
  }
}
