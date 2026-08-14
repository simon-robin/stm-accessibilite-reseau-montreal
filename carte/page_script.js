(function(){
  const C = {
    acc:'#3987e5', nacc:'#e66767', neutral:'#454b55',
    line:'#262a31', ink:'#f2f4f7', ink2:'#b9bfc9', muted:'#7e858f', surface:'#15171b'
  };

  // ---------- Projection ----------
  const S = DATA.stops;                       // [lat, lon, acces, abri, nbLignes, nom, horaire[24], metro]
  let minLa= 90, maxLa=-90, minLo= 180, maxLo=-180;
  for(const s of S){
    if(s[0]<minLa)minLa=s[0]; if(s[0]>maxLa)maxLa=s[0];
    if(s[1]<minLo)minLo=s[1]; if(s[1]>maxLo)maxLo=s[1];
  }
  const padLa=(maxLa-minLa)*0.03, padLo=(maxLo-minLo)*0.03;
  minLa-=padLa; maxLa+=padLa; minLo-=padLo; maxLo+=padLo;

  const cv  = document.getElementById('map');
  const ctx = cv.getContext('2d');
  const W = cv.width, H = cv.height;

  // Mercator-ish: corrige l'aplatissement en latitude
  const latCorr = Math.cos((minLa+maxLa)/2 * Math.PI/180);
  const dataW = (maxLo-minLo) * latCorr;
  const dataH = (maxLa-minLa);
  const scale = Math.min(W/dataW, H/dataH) * 0.94;
  const offX = (W - dataW*scale)/2;
  const offY = (H - dataH*scale)/2;

  function px(lon){ return offX + (lon-minLo)*latCorr*scale; }
  function py(lat){ return offY + (maxLa-lat)*scale; }

  // ---------- Grille spatiale pour le hover ----------
  const CELL = 26;
  const grid = new Map();
  const pts = S.map((s,i)=>{
    const x = px(s[1]), y = py(s[0]);
    const key = ((x/CELL)|0)+':'+((y/CELL)|0);
    if(!grid.has(key)) grid.set(key, []);
    grid.get(key).push(i);
    return {x, y, i};
  });

  // ---------- Rendu ----------
  let view = 'acces';
  let curHour = 7;
  let modeFilter = 'all';   // 'all' | 'bus' | 'metro'

  function stopVisible(s){
    return modeFilter==='all' || (modeFilter==='metro' ? !!s[7] : !s[7]);
  }
  function lineVisible(L){
    return modeFilter==='all' || (modeFilter==='metro' ? !!L.m : !L.m);
  }

  // Plus fort volume observé, toutes heures et tous arrêts confondus. Une échelle UNIQUE (et non
  // une échelle par heure) est essentielle : sinon la nuit calme et l'heure de pointe se
  // normalisent chacune à leur propre maximum et paraissent aussi intenses l'une que l'autre.
  let HEAT_MAX = 1;
  for(const s of S){
    const h = s[6];
    if(!h) continue;
    for(let i=0;i<24;i++) if(h[i]>HEAT_MAX) HEAT_MAX=h[i];
  }

  function colorFor(s){
    if(view==='acces') return s[2] ? C.acc : C.nacc;
    if(view==='abri')  return s[3] ? C.acc : C.neutral;
    return C.acc;
  }
  function radiusFor(s){
    const metroBonus = s[7] ? 2 : 0;
    if(view==='hub') return 2.2 + Math.min(s[4],14)*0.85 + metroBonus*0.5;
    return 3.1 + metroBonus;
  }

  // ---------- Heatmap (vue horaire) ----------
  const HEAT_STOPS = [
    [0.00, [44,86,220]],
    [0.35, [34,184,200]],
    [0.62, [242,211,60]],
    [0.82, [255,125,60]],
    [1.00, [255,59,59]],
  ];
  function heatColor(t){
    let i=0;
    while(i<HEAT_STOPS.length-2 && t>HEAT_STOPS[i+1][0]) i++;
    const [t0,c0]=HEAT_STOPS[i], [t1,c1]=HEAT_STOPS[i+1];
    const f = t1>t0 ? (t-t0)/(t1-t0) : 0;
    return [
      Math.round(c0[0]+(c1[0]-c0[0])*f),
      Math.round(c0[1]+(c1[1]-c0[1])*f),
      Math.round(c0[2]+(c1[2]-c0[2])*f),
    ];
  }
  function heatRadius(v){
    const t = Math.pow(Math.min(1, v/HEAT_MAX), 0.55);
    return {t, r: 3+32*t};
  }
  function drawHeatmap(){
    // silhouette faible de tous les arrêts, pour le contexte géographique
    for(let i=0;i<S.length;i++){
      const s = S[i];
      if(!stopVisible(s)) continue;
      const pt = pts[i];
      ctx.beginPath(); ctx.arc(pt.x, pt.y, 1.1, 0, 6.2832);
      ctx.fillStyle = 'rgba(255,255,255,.12)'; ctx.fill();
    }
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    for(let i=0;i<S.length;i++){
      const s = S[i];
      if(!stopVisible(s) || !s[6]) continue;
      const v = s[6][curHour];
      if(v<=0) continue;
      const {t, r} = heatRadius(v);
      const pt = pts[i];
      const [cr,cg,cb] = heatColor(t);
      const grad = ctx.createRadialGradient(pt.x,pt.y,0, pt.x,pt.y,r);
      grad.addColorStop(0, `rgba(${cr},${cg},${cb},${0.55+0.35*t})`);
      grad.addColorStop(1, `rgba(${cr},${cg},${cb},0)`);
      ctx.beginPath(); ctx.arc(pt.x, pt.y, r, 0, 6.2832);
      ctx.fillStyle = grad;
      ctx.fill();
    }
    ctx.restore();
  }

  function draw(hoverIdx){
    ctx.clearRect(0,0,W,H);
    ctx.fillStyle = C.surface;
    ctx.fillRect(0,0,W,H);

    // Tracés du réseau (contexte) — bus d'abord, métro par-dessus (plus large, contour marqué),
    // dans leurs couleurs officielles STM
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    ctx.globalAlpha = 0.55;
    for(const L of DATA.lignes){
      if(L.m || !lineVisible(L)) continue;
      const p = L.p;
      if(p.length<2) continue;
      ctx.strokeStyle = '#'+(L.c||'2f343d');
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(px(p[0][1]), py(p[0][0]));
      for(let k=1;k<p.length;k++) ctx.lineTo(px(p[k][1]), py(p[k][0]));
      ctx.stroke();
    }
    for(const L of DATA.lignes){
      if(!L.m || !lineVisible(L)) continue;
      const p = L.p;
      if(p.length<2) continue;
      ctx.beginPath();
      ctx.moveTo(px(p[0][1]), py(p[0][0]));
      for(let k=1;k<p.length;k++) ctx.lineTo(px(p[k][1]), py(p[k][0]));
      // contour sombre pour détacher la ligne du fond, puis couleur officielle par-dessus
      ctx.globalAlpha = 0.55;
      ctx.strokeStyle = '#0b0d10';
      ctx.lineWidth = 6.5;
      ctx.stroke();
      ctx.globalAlpha = 0.95;
      ctx.strokeStyle = '#'+(L.c||'2f343d');
      ctx.lineWidth = 4;
      ctx.stroke();
    }
    ctx.globalAlpha = 1;

    if(view==='horaire'){
      drawHeatmap();
    } else {
      // Arrêts — non prioritaires d'abord, puis mis en avant au-dessus
      const front = [];
      for(let i=0;i<S.length;i++){
        const s = S[i];
        if(!stopVisible(s)) continue;
        const highlight = (view==='acces' && !s[2]) || (view==='abri' && !s[3]);
        if(highlight){ front.push(i); continue; }
        const pt = pts[i];
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, radiusFor(s), 0, 6.2832);
        ctx.fillStyle = colorFor(s);
        ctx.globalAlpha = view==='hub' ? 0.5 : 0.62;
        ctx.fill();
        if(s[7]){
          ctx.globalAlpha = 0.8; ctx.lineWidth = 1.3;
          ctx.strokeStyle = 'rgba(255,255,255,.6)'; ctx.stroke();
        }
      }
      ctx.globalAlpha = 1;
      for(const i of front){
        const s = S[i], pt = pts[i];
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, radiusFor(s)+0.5, 0, 6.2832);
        ctx.fillStyle = colorFor(s);
        ctx.globalAlpha = 0.92;
        ctx.fill();
        if(s[7]){
          ctx.lineWidth = 1.3;
          ctx.strokeStyle = 'rgba(255,255,255,.6)'; ctx.stroke();
        }
      }
      ctx.globalAlpha = 1;
    }

    // Anneau de surface 2px sur l'arrêt survolé
    if(hoverIdx!=null && stopVisible(S[hoverIdx])){
      const s = S[hoverIdx], pt = pts[hoverIdx];
      const rBase = view==='horaire'
        ? (s[6] ? heatRadius(s[6][curHour]).r : 3)
        : radiusFor(s);
      ctx.beginPath();
      ctx.arc(pt.x, pt.y, rBase+5, 0, 6.2832);
      ctx.fillStyle = view==='horaire' ? C.ink : colorFor(s);
      ctx.fill();
      ctx.lineWidth = 3;
      ctx.strokeStyle = C.surface;
      ctx.stroke();
      ctx.lineWidth = 2;
      ctx.strokeStyle = C.ink;
      ctx.beginPath();
      ctx.arc(pt.x, pt.y, rBase+7.5, 0, 6.2832);
      ctx.stroke();
    }
  }

  // ---------- Légende ----------
  const LEGENDS = {
    acces:[['Accessible',C.acc],['Non accessible',C.nacc]],
    abri: [['Avec abribus',C.acc],['Sans abribus',C.neutral]],
    hub:  [['Taille = nombre de lignes desservies',C.acc]]
  };
  function renderLegend(){
    if(view==='horaire'){
      document.getElementById('legend').innerHTML =
        `<span class="heatbar">Faible<span class="heatramp"></span>Intense — passages à ${curHour} h</span>`;
      return;
    }
    document.getElementById('legend').innerHTML =
      LEGENDS[view].map(([lbl,col])=>
        `<span class="lg"><span class="dot" style="background:${col}"></span>${lbl}</span>`
      ).join('');
  }

  // ---------- Hover ----------
  const tip = document.getElementById('tip');
  let last = null;

  cv.addEventListener('mousemove', e=>{
    const r = cv.getBoundingClientRect();
    const mx = (e.clientX-r.left) * (W/r.width);
    const my = (e.clientY-r.top)  * (H/r.height);
    const gx = (mx/CELL)|0, gy = (my/CELL)|0;

    let best=null, bestD=Infinity;
    for(let dx=-1;dx<=1;dx++) for(let dy=-1;dy<=1;dy++){
      const arr = grid.get((gx+dx)+':'+(gy+dy));
      if(!arr) continue;
      for(const i of arr){
        if(!stopVisible(S[i])) continue;
        const d = (pts[i].x-mx)**2 + (pts[i].y-my)**2;
        if(d<bestD){ bestD=d; best=i; }
      }
    }
    const HIT = 22*22;
    if(best!=null && bestD<HIT){
      if(best!==last){ last=best; draw(best); }
      const s = S[best];
      const lignes = s[4]===1 ? '1 ligne' : s[4]+' lignes';
      const modeLine = s[7] ? '<br>Station de métro' : '';
      const horaireLine = view!=='horaire' ? '' :
        (s[6] ? `<br>${s[6][curHour].toLocaleString('fr-CA')} passages à ${curHour} h`
              : '<br>Pas de donnée horaire');
      tip.innerHTML =
        `<div class="tip-n">${s[5]}</div>
         <div class="tip-r">${lignes} desservie${s[4]>1?'s':''}${modeLine}<br>
         ${s[2]?'Accessible en fauteuil':'Non accessible en fauteuil'}<br>
         ${s[3]?'Abribus présent':'Pas d\'abribus'}${horaireLine}</div>`;
      tip.style.opacity = 1;
      const lx = (pts[best].x/W)*r.width, ly = (pts[best].y/H)*r.height;
      tip.style.left = Math.min(Math.max(lx+16,4), r.width-250)+'px';
      tip.style.top  = Math.max(ly-14, 4)+'px';
    } else if(last!==null){
      last=null; draw(null); tip.style.opacity=0;
    }
  });
  cv.addEventListener('mouseleave', ()=>{ last=null; draw(null); tip.style.opacity=0; });

  // ---------- Onglets ----------
  const hourbar   = document.getElementById('hourbar');
  const maphint   = document.getElementById('maphint');
  const HINT_DEFAULT = maphint.textContent;
  const HINT_HORAIRE = DATA.temporal
    ? `Service pondéré d'un ${new Date(DATA.temporal.date+'T12:00:00').toLocaleDateString('fr-CA',{weekday:'long', day:'numeric', month:'long'})} normal — survolez la carte`
    : HINT_DEFAULT;

  document.querySelectorAll('.tab').forEach(btn=>{
    btn.addEventListener('click', ()=>{
      document.querySelectorAll('.tab').forEach(b=>b.setAttribute('aria-selected','false'));
      btn.setAttribute('aria-selected','true');
      view = btn.dataset.view;
      hourbar.hidden = view!=='horaire';
      maphint.textContent = view==='horaire' ? HINT_HORAIRE : HINT_DEFAULT;
      if(view!=='horaire') stopPlay();
      renderLegend(); draw(null); tip.style.opacity=0;
    });
  });

  // ---------- Toggle Bus / Métro ----------
  document.querySelectorAll('#modetoggle button').forEach(btn=>{
    btn.addEventListener('click', ()=>{
      document.querySelectorAll('#modetoggle button').forEach(b=>b.setAttribute('aria-pressed','false'));
      btn.setAttribute('aria-pressed','true');
      modeFilter = btn.dataset.mode;
      draw(null); tip.style.opacity=0;
    });
  });

  // ---------- Barre horaire ----------
  const slider = document.getElementById('hourslider');
  const hourlabel = document.getElementById('hourlabel');
  const playBtn = document.getElementById('hourplay');
  let playTimer = null;

  function setHour(h){
    curHour = h;
    slider.value = h;
    hourlabel.textContent = h+' h';
    if(view==='horaire'){ renderLegend(); draw(last); }
  }
  function stopPlay(){
    if(playTimer){ clearInterval(playTimer); playTimer=null; }
    playBtn.textContent = '▶';
    playBtn.setAttribute('aria-pressed','false');
  }
  slider.addEventListener('input', ()=>{ stopPlay(); setHour(+slider.value); });
  playBtn.addEventListener('click', ()=>{
    if(playTimer){ stopPlay(); return; }
    playBtn.textContent = '⏸';
    playBtn.setAttribute('aria-pressed','true');
    playTimer = setInterval(()=> setHour((curHour+1)%24), 1000);
  });

  renderLegend();
  draw(null);

  // ---------- Barres : mode + métro ----------
  const comp = DATA.comp;
  const modeRows = [
    {lbl:'Bus',   pct:comp.bus.pct_acces,   a:comp.bus.acces,   t:comp.bus.total,   c:C.acc},
    {lbl:'Métro', pct:comp.metro.pct_acces, a:comp.metro.acces, t:comp.metro.total, c:C.nacc},
  ];
  const metroRows = comp.metro_lignes
    .slice().sort((x,y)=>y.pct_acces-x.pct_acces)
    .map(m=>({lbl:'— '+m.nom, pct:m.pct_acces, a:m.acces, t:m.total, c:C.nacc}));
  const allMode = modeRows.concat(metroRows);

  document.getElementById('bars-mode').innerHTML = allMode.map(r=>`
    <div class="brow">
      <div class="blabel">${r.lbl}</div>
      <div class="btrack"><div class="bfill" style="width:${r.pct}%;background:${r.c}"></div></div>
      <div class="bval">${r.pct.toFixed(1).replace('.',',')}%</div>
    </div>`).join('');

  document.getElementById('tbl-mode').innerHTML = allMode.map(r=>`
    <tr><td>${r.lbl.replace('— ','Ligne ')}</td>
    <td class="num">${r.a.toLocaleString('fr-CA')}</td>
    <td class="num">${r.t.toLocaleString('fr-CA')}</td>
    <td class="num">${r.pct.toFixed(1).replace('.',',')}%</td></tr>`).join('');

  // ---------- Stacked : croisement ----------
  const cr = DATA.cross;
  const tot = cr.acces_abri + cr.acces_seul + cr.abri_seul + cr.ni_ni;
  const segs = [
    {lbl:'Accessible + abribus', v:cr.acces_abri, c:C.acc,     a:1},
    {lbl:'Accessible seulement', v:cr.acces_seul, c:C.acc,     a:.45},
    {lbl:'Abribus seulement',    v:cr.abri_seul,  c:C.neutral, a:1},
    {lbl:'Ni accès ni abri',     v:cr.ni_ni,      c:C.nacc,    a:1},
  ];
  document.getElementById('stack').innerHTML = segs.map(s=>{
    const p = 100*s.v/tot;
    return `<div class="seg" style="width:${p}%;background:${s.c};opacity:${s.a}"
      >${p>7?p.toFixed(1).replace('.',',')+'%':''}</div>`;
  }).join('');
  document.getElementById('stack-legend').innerHTML = segs.map(s=>{
    const p = 100*s.v/tot;
    return `<div class="stl">
      <span class="dot" style="background:${s.c};opacity:${s.a}"></span>
      ${s.lbl} — <b>${s.v.toLocaleString('fr-CA')}</b> arrêts (${p.toFixed(1).replace('.',',')}%)
    </div>`;
  }).join('');

  // ---------- Barres : géographie ----------
  const bands = DATA.geo.bands;
  const minBand = Math.min(...bands.map(b=>b.pct_acces));
  document.getElementById('bars-geo').innerHTML = bands.map(b=>`
    <div class="brow">
      <div class="blabel">${b.lbl}</div>
      <div class="btrack"><div class="bfill" style="width:${b.pct_acces}%;background:${b.pct_acces===minBand?C.nacc:C.acc}"></div></div>
      <div class="bval">${b.pct_acces.toFixed(1).replace('.',',')}%</div>
    </div>`).join('');

  document.getElementById('tbl-geo').innerHTML = bands.map(b=>`
    <tr><td>${b.lbl}</td>
    <td class="num">${b.n.toLocaleString('fr-CA')}</td>
    <td class="num">${b.pct_acces.toFixed(1).replace('.',',')}%</td>
    <td class="num">${b.pct_abri.toFixed(1).replace('.',',')}%</td></tr>`).join('');

  // ---------- Barres : pires lignes ----------
  document.getElementById('bars-worst').innerHTML = DATA.worst.map(w=>`
    <div class="brow">
      <div class="blabel">Ligne ${w.route}</div>
      <div class="btrack"><div class="bfill" style="width:${w.pct_acces}%;background:${C.nacc}"></div></div>
      <div class="bval">${w.pct_acces.toFixed(1).replace('.',',')}%</div>
    </div>`).join('');
})();
