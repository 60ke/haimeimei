"""Build HTTP clients with this application's selected proxy policy."""
import urllib.parse
import urllib.request


def opener(*extra, config=None):
    if config is None:
        from translate import prefs
        config = prefs()
    mode = config.get('proxy_mode', 'system')
    handlers = list(extra)
    if mode == 'direct':
        handlers.append(urllib.request.ProxyHandler({}))
    elif mode == 'manual':
        address = config.get('proxy_url', '').strip()
        url = urllib.parse.urlsplit(address)
        if url.scheme not in ('http', 'https') or not url.hostname:
            raise ValueError('代理地址需要包含 http:// 或 https:// 和主机名')
        handlers.append(urllib.request.ProxyHandler({'https': address, 'http': address}))
        if config.get('proxy_auth'):
            credentials = urllib.request.HTTPPasswordMgrWithDefaultRealm()
            credentials.add_password(None, address, config.get('proxy_user', ''), config.get('proxy_password', ''))
            handlers.append(urllib.request.ProxyBasicAuthHandler(credentials))
    return urllib.request.build_opener(*handlers)
