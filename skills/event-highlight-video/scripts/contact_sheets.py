"""전체 사진·영상 썸네일 모음 → _sheet_MM-DD_N.jpg (파일명, 촬영시각, 영상 길이 V, 세로 표시). index.json 필요(make_video.py --plan)."""
import json as _j, os as _o
_WORK = _o.getcwd()
_SRC = _o.path.join(_WORK, (_j.load(open("captions.json", encoding="utf-8")).get("src_dir", ".") if _o.path.exists("captions.json") else "."))
_o.chdir(_SRC)                                  # index.json·zip·낱장 파일은 사진 폴더(src_dir) 기준
import json,io,os,zipfile,subprocess,sys
from PIL import Image,ImageDraw,ImageFont,ImageOps
import pillow_heif,imageio_ffmpeg
pillow_heif.register_heif_opener()
FF=imageio_ffmpeg.get_ffmpeg_exe()
items=sorted(json.load(open('index.json',encoding='utf-8')),key=lambda x:x['t'])
os.makedirs('_thumbs',exist_ok=True)
zs={}
def zf(z):
    zs.setdefault(z,zipfile.ZipFile(z));return zs[z]
f=ImageFont.truetype('C:/Windows/Fonts/malgunbd.ttf',15)
tiles=[]
for k,x in enumerate(items):
    b=os.path.basename(x['name']); tp=f'_thumbs/{b}.jpg'
    if not os.path.exists(tp):
        try:
            if x['video']:
                open('_v.tmp','wb').write(zf(x['zip']).read(x['name']) if x.get('zip') else open(x['name'],'rb').read())
                ss=max(0,(x.get('dur') or 2)/2)
                subprocess.run([FF,'-loglevel','error','-y','-ss',str(ss),'-i','_v.tmp','-frames:v','1','-vf','scale=320:320:force_original_aspect_ratio=decrease',tp])
            else:
                im=Image.open(io.BytesIO(zf(x['zip']).read(x['name']) if x.get('zip') else open(x['name'],'rb').read())); im.draft('RGB',(640,640))
                im=ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((320,320)); im.save(tp,quality=80)
        except Exception as e: print('fail',b,e); continue
    tiles.append((x,tp))
    print(f'\r{k+1}/{len(items)}',end='',flush=True)
print()
C,R=6,5;TW,TH=320,240
for day in sorted({x['t'][:10] for x,_ in tiles}):
    dt=[t for t in tiles if t[0]['t'][:10]==day]
    for s in range(0,len(dt),C*R):
        sh=Image.new('RGB',(C*TW,R*(TH+22)),(30,30,30));d=ImageDraw.Draw(sh)
        for j,(x,tp) in enumerate(dt[s:s+C*R]):
            im=Image.open(tp);im.thumbnail((TW,TH));cx,cy=(j%C)*TW,(j//C)*(TH+22)
            sh.paste(im,(cx+(TW-im.width)//2,cy+(TH-im.height)//2))
            lab=f"{os.path.basename(x['name'])} {x['t'][11:16]}"+(f" V{(x.get('dur') or 0):.0f}s" if x['video'] else '')+(' 세로' if x['w']<=x['h']*1.2 else '')
            d.text((cx+4,cy+TH+2),lab,font=f,fill=(255,230,80) if x['video'] else (240,240,240))
        sh.save(_o.path.join(_WORK, f'_sheet_{day[5:]}_{s//(C*R)+1}.jpg'),quality=82)
print('sheets ->', _WORK)
