# Gera o CSS do tema escuro a partir das cores do <style> principal do index.html.
# Uso: pip install tinycss2 && python tools/gerar-tema-escuro.py index.html > /tmp/dark.css
# Depois troque o conteúdo de <style id="darkTheme"> pelo resultado. Sem dados pessoais.
import re,sys,colorsys,tinycss2
src=open(sys.argv[1],encoding='utf-8').read()
m=re.search(r'<style>(.*?)</style>',src,re.S);css=m.group(1)
PROPS=re.compile(r'^(color|background|background-color|background-image|border|border-(top|bottom|left|right)(-color)?|border-color|box-shadow|outline|outline-color|fill|stroke|text-decoration-color|caret-color|accent-color)$')
def hexrgb(h):
    h=h.lstrip('#')
    if len(h)==3:h=''.join(c*2 for c in h)
    return tuple(int(h[i:i+2],16)/255 for i in (0,2,4))
def conv(r,g,b,bg):
    h,l,s=colorsys.rgb_to_hls(r,g,b)
    # inverte a claridade; fundos claros ficam bem escuros, textos escuros ficam claros
    if bg:
        nl=0.10+(1-l)*0.80 if l>0.5 else l*0.9
        if l>0.5: s=s*0.55
    else:
        if l<0.5: nl=1-l*0.85; s=s*0.6
        else: nl=l
    r2,g2,b2=colorsys.hls_to_rgb(h,max(0,min(1,nl)),s)
    return '#%02x%02x%02x'%tuple(round(x*255) for x in (r2,g2,b2))
def mapval(v,bg):
    v=re.sub(r'#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b',lambda m:conv(*hexrgb(m.group(0)),bg),v)
    def rgba(m):
        p=[x.strip() for x in m.group(2).split(',')];r,g,b=[int(float(x))/255 for x in p[:3]];c=conv(r,g,b,bg)
        rr,gg,bb=hexrgb(c);a=(','+p[3]) if len(p)>3 else ''
        return f"{m.group(1)}({round(rr*255)},{round(gg*255)},{round(bb*255)}{a})"
    v=re.sub(r'(rgba?)\(([^)]*)\)',rgba,v)
    v=re.sub(r'\bwhite\b',conv(1,1,1,bg),v);return v
def pref(sel):
    out=[]
    for s in sel.split(','):
        s=s.strip()
        if not s:continue
        if s.startswith(':root') or s=='html':out.append('html.dark')
        elif s.startswith('html'):out.append('html.dark'+s[4:])
        else:out.append('html.dark '+s)
    return ','.join(out)
def rules(nodes):
    out=[]
    for n in nodes:
        if n.type=='qualified-rule':
            sel=tinycss2.serialize(n.prelude).strip()
            decls=tinycss2.parse_declaration_list(n.content,skip_whitespace=True,skip_comments=True)
            got=[]
            for d in decls:
                if d.type!='declaration':continue
                name=d.lower_name;val=tinycss2.serialize(d.value).strip()
                if name.startswith('--'):
                    if name in ('--ink','--sub'):got.append(f'{name}:{mapval(val,False)}')
                    elif name in ('--soft','--line','--navy'):got.append(f'{name}:{mapval(val,True)}')
                    continue
                if not PROPS.match(name):continue
                if not re.search(r'#[0-9a-f]{3,6}|rgba?\(|\bwhite\b',val,re.I):continue
                got.append(f"{name}:{mapval(val,name.startswith(('background','border','outline','box-shadow')))}{' !important' if d.important else ''}")
            if got:out.append(pref(sel)+'{'+';'.join(got)+'}')
        elif n.type=='at-rule' and n.lower_at_keyword=='media' and n.content:
            pre=tinycss2.serialize(n.prelude).strip()
            if 'print' in pre:continue  # impressão fica sempre clara
            inner=rules(tinycss2.parse_rule_list(n.content,skip_whitespace=True,skip_comments=True))
            if inner:out.append('\x00@media screen and '+pre+'{'+''.join(inner)+'}')
    return out
out=rules(tinycss2.parse_stylesheet(css,skip_whitespace=True,skip_comments=True))
top=''.join(x for x in out if not x.startswith('\x00'));med=''.join(x[1:] for x in out if x.startswith('\x00'))
dark='@media screen{html.dark{color-scheme:dark}'+top+'}'+med
print(dark)
