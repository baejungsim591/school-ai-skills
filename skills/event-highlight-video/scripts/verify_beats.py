import json
tl=json.load(open('_timeline.json',encoding='utf-8'))
starts=[c[0] for c in tl['captions'] if c[3]]
off=[s for s in starts if s%15]
print('segment starts',len(starts),'off-beat',len(off),off[:10])
