"""Shared JSON-RPC transport for local Agent tools."""
import json
import sys


def serve(server_name, tools_list, dispatch):
    for line in sys.stdin:
        ident=None
        try:
            req=json.loads(line)
            if not isinstance(req,dict) or req.get('jsonrpc')!='2.0' or not isinstance(req.get('method'),str):
                raise ValueError('Invalid request')
            if 'id' not in req:continue
            ident=req['id']
            method=req['method']
            params=req.get('params',{})
            if method=='initialize':
                versions=('2024-11-05','2025-03-26','2025-06-18','2025-11-25')
                version=params.get('protocolVersion')
                result=dict(protocolVersion=version if version in versions else versions[-1],
                            capabilities={'tools':{}},serverInfo={'name':server_name,'version':'1.0'})
            elif method=='ping':result={}
            elif method=='tools/list':result=dict(tools=tools_list())
            elif method=='tools/call':
                try:
                    data=dispatch(params['name'],params.get('arguments',{}))
                    result={'content':[data if data.get('type')=='image' else dict(type='text',text=json.dumps(data,ensure_ascii=False))]}
                except (Exception,SystemExit) as err:
                    result=dict(isError=True,content=[dict(type='text',text=str(err))])
            else:raise KeyError(method)
            reply=dict(result=result)
        except json.JSONDecodeError:reply=dict(error=dict(code=-32700,message='Parse error'))
        except KeyError:reply=dict(error=dict(code=-32601,message='Method not found'))
        except Exception as err:reply=dict(error=dict(code=-32600,message=str(err)))
        print(json.dumps(dict(jsonrpc='2.0',id=ident,**reply),ensure_ascii=False),flush=True)
