/* HACHIMAN STUDIO — 會動的主視覺（no dependencies）
   原本的圖一筆都不重畫：一張控制圖（tools/make_motion.py 產生）說明哪裡會擺、哪裡發光、哪裡起霧，
   這支程式照著它用 WebGL 把同一張圖畫出來。畫不出來、使用者要求減少動態，或開了省流量時，就停在原圖。
   首頁大圖和遊戲介紹頁的主圖自己會動，其他遊戲的封面在滑鼠移上去時才動；全站只用一塊畫布。 */
(function () {
  'use strict';

  var arts = Array.prototype.slice.call(document.querySelectorAll('img[data-motion]'));
  var calm = window.matchMedia('(prefers-reduced-motion: reduce)');
  var link = navigator.connection || {};
  if (!arts.length || !window.WebGLRenderingContext || calm.matches || link.saveData) return;
  var main = arts.filter(function (i) { return i.hasAttribute('data-motion-auto'); })[0] || null;   // 自己會動的那一張
  var hover = window.matchMedia('(hover: hover)').matches;
  if (!main && !hover) return;   // 例如手機上的遊戲庫：沒有圖會自己動，也滑不上去，不用開 WebGL

  var ROOT = document.documentElement.getAttribute('data-root') || '';
  var KEY = 'hs-motion';
  var off = false;
  var dead = false;   // 畫布被瀏覽器收回之後，這一頁就停在原圖
  try { off = localStorage.getItem(KEY) === 'off'; } catch (e) { /* 不能存就每次都從會動開始 */ }

  /* 控制圖由左到右三格：
     1 擺動（紅＝左右、綠＝上下，128 是不動；藍＝先後）
     2 紅＝光、綠＝霧、藍＝火
     3 紅＝飄落物會被擋住的地方 */
  var PIC_V = 'attribute vec2 p;varying vec2 v;void main(){v=vec2(p.x*.5+.5,.5-p.y*.5);gl_Position=vec4(p,0.,1.);}';
  var PIC_F = [
    'precision highp float;varying vec2 v;uniform sampler2D pic,map;uniform float t;uniform vec4 fog;uniform vec4 k;',
    'float h(vec2 p){p=fract(p*vec2(123.34,345.45));p+=dot(p,p+34.345);return fract(p.x*p.y);}',
    'float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}',
    'float cloud(vec2 p){return n(p)*.5+n(p*2.1+7.3)*.28+n(p*4.3+1.7)*.15+n(p*8.7)*.07;}',
    'vec3 cell(float i){return texture2D(map,vec2((clamp(v.x,.002,.998)+i)/3.,v.y)).rgb;}',
    'void main(){',
    '  vec3 a=cell(0.),b=cell(1.);',
    '  vec2 w=(a.rg-.50196)*2.;',
    '  float ph=a.b*6.2832,gust=.72+.28*sin(t*.41+ph*.3);',
    '  float s=(sin(t*k.y-ph)*.68+sin(t*k.y*1.73-ph*1.6+1.1)*.32)*gust;',
    '  vec2 d=w*s*k.x;',
    '  float up=t*sign(k.w);',                                            // 火苗往上竄；k.w 是負的就往下流（瀑布）
    '  d+=b.b*k.w*vec2(n(vec2(v.x*46.,v.y*26.+up*2.6))-.5,n(vec2(v.x*34.+9.,v.y*20.+up*3.4))-.5)*2.;',
    '  vec3 c=texture2D(pic,v+d/vec2(1280.,720.)).rgb;',
    '  float f=n(vec2(t*1.3,ph*3.))*.62+n(vec2(t*4.7,ph*5.+3.))*.38;',
    '  c*=1.+b.r*k.z*(f*2.-1.);',
    '  float m=cloud(vec2(v.x*3.1+t*.035,v.y*5.6+t*.008))*.6+cloud(vec2(v.x*5.3+t*.06,v.y*8.4-t*.011)+4.)*.4;',
    '  c=mix(c,fog.rgb,b.g*fog.a*smoothstep(.3,.74,m));',
    '  gl_FragColor=vec4(c,1.);',
    '}'].join('\n');

  /* 飄落物：每一片都有自己的路線，從時間直接算位置，不用逐格累加 */
  var BIT_V = [
    'attribute vec4 s;attribute float i;uniform float t,wide;uniform vec4 from,way,look;varying float a,ang,flip,kind;varying vec2 at;',
    'void main(){',
    '  float life=mix(look.x,look.y,s.z),age=mod(t+s.w*life*7.,life),turn=floor((t+s.w*life*7.)/life);',
    '  vec2 r=fract(s.xy+turn*vec2(.618,.414));',
    '  vec2 p=mix(from.xy,from.zw,r)+way.xy*age*(.75+.5*s.z);',
    '  p+=way.zw*vec2(sin(age*1.1+s.x*6.3),cos(age*.9+s.y*6.3));',
    '  at=p;a=smoothstep(0.,.12,age/life)*(1.-smoothstep(.8,1.,age/life));',
    '  ang=s.x*6.3+age*(s.y-.5)*2.4+sin(age*1.6+s.z*6.)*.7;flip=.35+.65*abs(cos(age*(.7+s.y)));kind=floor(s.y*3.999);',
    '  gl_PointSize=mix(look.z,look.w,s.x*s.x)*wide/1280.;gl_Position=vec4(p.x*2.-1.,1.-p.y*2.,0.,1.);',
    '}'].join('\n');
  var BIT_F = [
    'precision highp float;varying float a,ang,flip,kind;varying vec2 at;uniform sampler2D bits,map;uniform float show;',
    'void main(){',
    '  vec2 q=gl_PointCoord-.5;float c=cos(ang),s=sin(ang);q=vec2(c*q.x-s*q.y,(s*q.x+c*q.y)/flip)*1.42;',
    '  if(abs(q.x)>.5||abs(q.y)>.5)discard;',
    '  float hide=texture2D(map,vec2((clamp(at.x,.002,.998)+2.)/3.,at.y)).r;',
    '  gl_FragColor=texture2D(bits,vec2((q.x+.5+kind)/4.,q.y+.5))*a*show*(1.-hide);',
    '}'].join('\n');

  var canvas = document.createElement('canvas');
  canvas.setAttribute('aria-hidden', 'true');
  var gl = canvas.getContext('webgl', { alpha: false, antialias: false, powerPreference: 'low-power' });
  if (!gl) return;

  function program(vs, fs) {
    var p = gl.createProgram();
    [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]].forEach(function (x) {
      var s = gl.createShader(x[0]);
      gl.shaderSource(s, x[1]); gl.compileShader(s); gl.attachShader(p, s);
    });
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) return null;
    var u = {};
    for (var i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) {
      var name = gl.getActiveUniform(p, i).name;
      u[name] = gl.getUniformLocation(p, name);
    }
    return { p: p, u: u };
  }
  function buffer(data) {
    var b = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, b);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW);
    return b;
  }
  var picture = program(PIC_V, PIC_F);
  var bits = program(BIT_V, BIT_F);
  if (!picture || !bits) return;
  var quad = buffer([-1, -1, 1, -1, -1, 1, 1, 1]);
  var MOST = 48;
  var rnd = 7;
  var seeds = [];
  for (var n = 0; n < MOST * 4; n++) { rnd = (rnd * 16807) % 2147483647; seeds.push(rnd / 2147483647); }
  var seedBuf = buffer(seeds);

  function texture(img, premultiply) {
    var tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, !!premultiply);
    gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
    [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]]
      .forEach(function (x) { gl.texParameteri(gl.TEXTURE_2D, x[0], x[1]); });
    return tex;
  }
  function load(src) {
    return new Promise(function (yes, no) {
      var i = new Image();
      i.onload = function () { yes(i); };
      i.onerror = no;
      i.src = src;
    });
  }
  function ready(img) {
    return img.complete && img.naturalWidth ? Promise.resolve(img) : new Promise(function (yes, no) {
      img.addEventListener('load', function () { yes(img); }, { once: true });
      img.addEventListener('error', no, { once: true });
    });
  }

  /* 一張圖要用的材質，第一次要動的時候才下載 */
  var kits = new Map();
  function kit(img) {
    if (!kits.has(img)) {
      var m = JSON.parse(img.dataset.motion);
      kits.set(img, Promise.all([ready(img), load(ROOT + m.map), m.bits ? load(ROOT + m.bits.src) : null]).then(function (x) {
        return { m: m, pic: texture(x[0]), map: texture(x[1]), bits: x[2] ? texture(x[2], true) : null };
      }));
    }
    return kits.get(img);
  }

  var now = null;      // 正在動的圖
  var want = null;     // 想要動的圖（還在下載）
  var clock = 0;
  var last = 0;
  var began = 0;
  var raf = 0;

  function size(img) {
    var w = Math.min(1280, Math.round(img.clientWidth * Math.min(window.devicePixelRatio || 1, 2)));
    var h = Math.round(w * img.clientHeight / Math.max(1, img.clientWidth));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  }
  function draw(set) {
    var m = set.m;
    var fog = m.fog || [0, 0, 0, 0];
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.disable(gl.BLEND);
    gl.useProgram(picture.p);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, set.pic);
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, set.map);
    gl.uniform1i(picture.u.pic, 0);
    gl.uniform1i(picture.u.map, 1);
    gl.uniform1f(picture.u.t, clock);
    gl.uniform4f(picture.u.fog, fog[0] / 255, fog[1] / 255, fog[2] / 255, fog[3]);
    gl.uniform4f(picture.u.k, m.reach, m.pace, m.glow || 0, m.fire || 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, quad);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(gl.getAttribLocation(picture.p, 'p'), 2, gl.FLOAT, false, 0, 0);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    if (!set.bits) return;
    var b = m.bits;
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, b.light ? gl.ONE : gl.ONE_MINUS_SRC_ALPHA);
    gl.useProgram(bits.p);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, set.bits);
    gl.uniform1i(bits.u.bits, 0);
    gl.uniform1i(bits.u.map, 1);
    gl.uniform1f(bits.u.t, clock);
    gl.uniform1f(bits.u.wide, canvas.width);
    gl.uniform1f(bits.u.show, b.show || 1);
    gl.uniform4fv(bits.u.from, b.from);
    gl.uniform4fv(bits.u.way, b.way);
    gl.uniform4fv(bits.u.look, b.look);
    gl.bindBuffer(gl.ARRAY_BUFFER, seedBuf);
    var at = gl.getAttribLocation(bits.p, 's');
    gl.enableVertexAttribArray(at);
    gl.vertexAttribPointer(at, 4, gl.FLOAT, false, 0, 0);
    gl.drawArrays(gl.POINTS, 0, Math.min(MOST, b.n));
  }
  function tick(ms) {
    raf = 0;
    if (!now) return;
    if (ms - last >= 30) {                             // 一秒約 30 格就夠順，也省電
      clock += Math.min(ms - last, 100) / 1000 * Math.min(1, (ms - began) / 900 + .1);   // 慢慢動起來，不要突然跳
      last = ms;
      draw(now.set);
    }
    raf = requestAnimationFrame(tick);
  }
  function stop() {
    want = null;
    if (!now) return;
    now.img.parentNode.classList.remove('live');
    now = null;
    if (raf) cancelAnimationFrame(raf);
    raf = 0;
  }
  function play(img) {
    if (dead || off || calm.matches || (now && now.img === img)) return;
    want = img;
    kit(img).then(function (set) {
      if (want !== img || off) return;
      if (now) now.img.parentNode.classList.remove('live');
      size(img);
      img.parentNode.appendChild(canvas);
      now = { img: img, set: set };
      last = began = performance.now();
      draw(set);
      canvas.getBoundingClientRect();                  // 先定位再淡入
      img.parentNode.classList.add('live');
      if (!raf) raf = requestAnimationFrame(tick);
    }).catch(function () { kits.delete(img); });
  }

  /* 自己會動的那一張：看得到才動 */
  var seen = false;
  function rest() { if (main && seen) play(main); else stop(); }
  if (main) {
    new IntersectionObserver(function (es) {
      seen = es[es.length - 1].isIntersecting;
      if (!now || now.img === main) rest();
    }, { threshold: .15 }).observe(main);
  }

  /* 其他封面：滑鼠移上去或用鍵盤選到時才動 */
  if (hover) {
    var wait = 0;
    arts.forEach(function (img) {
      if (img === main) return;
      var card = img.closest('li') || img.parentNode;
      var enter = function () { clearTimeout(wait); wait = setTimeout(function () { play(img); }, 90); };
      var leave = function () { clearTimeout(wait); wait = setTimeout(rest, 260); };
      card.addEventListener('pointerenter', enter);
      card.addEventListener('pointerleave', leave);
      card.addEventListener('focusin', enter);
      card.addEventListener('focusout', leave);
    });
  }
  window.addEventListener('resize', function () { if (now) { size(now.img); draw(now.set); } });
  var toggles = Array.prototype.slice.call(document.querySelectorAll('[data-motion-toggle]'));
  canvas.addEventListener('webglcontextlost', function () {
    stop();
    dead = true;
    canvas.remove();
    toggles.forEach(function (b) { b.hidden = true; });
  });

  /* 暫停鈕：記在這個瀏覽器裡 */
  toggles.forEach(function (b) {
    var paint = function () { b.classList.toggle('is-off', off); b.setAttribute('aria-label', off ? b.dataset.play : b.dataset.pause); b.title = off ? b.dataset.play : b.dataset.pause; };
    paint();
    b.hidden = false;
    b.addEventListener('click', function () {
      off = !off;
      try { localStorage.setItem(KEY, off ? 'off' : 'on'); } catch (e) { /* 這次有效就好 */ }
      paint();
      if (off) stop(); else rest();
    });
  });
  calm.addEventListener('change', function () { if (calm.matches) stop(); else rest(); });
})();
