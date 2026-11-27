#!/usr/bin/env python3
"""VLM — vision-language model interface (Module C).
Tries real hosted VLM backends; NEVER fabricates descriptions.
Every result carries backend + verification status.
Statuses: DESCRIBED (model output, unverified) | UNVERIFIED | UNAVAILABLE"""
import os, json, base64, urllib.request

def _post_json(url, payload, timeout=60):
    req=urllib.request.Request(url,data=json.dumps(payload).encode(),
        headers={'Content-Type':'application/json','User-Agent':'OMEGA-vision/1'})
    return json.loads(urllib.request.urlopen(req,timeout=timeout).read())

def describe_pollinations(image_path, prompt=None, timeout=60):
    """Try pollinations text API with image input (OpenAI-style).
    Returns dict or raises."""
    b64=base64.b64encode(open(image_path,'rb').read()).decode()
    ext=os.path.splitext(image_path)[1].lower().lstrip('.') or 'png'
    mime={'png':'image/png','jpg':'image/jpeg','jpeg':'image/jpeg','webp':'image/webp'}.get(ext,'image/png')
    q=prompt or ('Describe this image precisely: objects, colors, positions, '
                 'spatial relationships, and anything unusual. Be terse and factual.')
    payload={'model':'openai',
             'messages':[{'role':'user','content':[
                 {'type':'text','text':q},
                 {'type':'image_url','image_url':{'url':f'data:{mime};base64,{b64}'}}]}]}
    return _post_json('https://text.pollinations.ai/',payload,timeout)

def describe(image_path, backend='pollinations', prompt=None):
    """Unified VLM interface. Honest statuses only."""
    if backend=='pollinations':
        try:
            r=describe_pollinations(image_path,prompt)
            # extract text from openai-style response
            txt=None
            try: txt=r['choices'][0]['message']['content']
            except Exception: txt=json.dumps(r)[:2000]
            return {'status':'DESCRIBED','backend':'pollinations:text-api',
                    'model':r.get('model'),'description':txt,
                    'verification':'model-generated interpretation — NOT verified fact',
                    'requires_human_review':True}
        except Exception as e:
            return {'status':'UNAVAILABLE','backend':'pollinations:text-api',
                    'error':str(e)[:300],
                    'note':'no local VLM; pixel-eval + HUMAN_REVIEW remain the fallback'}
    return {'status':'UNVERIFIED','backend':backend,'note':'unknown backend'}
