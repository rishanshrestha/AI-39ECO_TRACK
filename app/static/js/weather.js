document.addEventListener('DOMContentLoaded', () => {

  // Live clock
  function updateClock() {
    const now = new Date();
    const opts = { timeZone: 'Asia/Kathmandu' };
    const t = document.getElementById('live-time');
    const d = document.getElementById('live-date');
    if (t) t.textContent = now.toLocaleTimeString('en-US',
      { ...opts, hour: '2-digit', minute: '2-digit', second: '2-digit' });
    if (d) d.textContent = now.toLocaleDateString('en-US',
      { ...opts, weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
  }
  updateClock();
  setInterval(updateClock, 1000);

  // Temperature count-up
  const tempEl = document.getElementById('current-temp');
  if (tempEl) {
    const target = parseInt(tempEl.textContent);
    let cur = target - 8;
    const step = () => {
      cur++;
      tempEl.textContent = cur + '°C';
      if (cur < target) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  // Weather effects
  const container = document.getElementById('weather-container');
  if (!container) return;
  const cond = container.dataset.condition;

  // Cloud shapes
  if (cond === 'clouds') {
    const layer = document.createElement('div');
    layer.className = 'cloud-layer';
    const sizes = [
      { w: 300, h: 60, top: 8, dur: 35, delay: 0 },
      { w: 200, h: 45, top: 18, dur: 50, delay: -15 },
      { w: 400, h: 80, top: 5,  dur: 60, delay: -30 },
    ];
    sizes.forEach(s => {
      const c = document.createElement('div');
      c.className = 'cloud-shape';
      c.style.cssText = `width:${s.w}px;height:${s.h}px;top:${s.top}%;
        animation-duration:${s.dur}s;animation-delay:${s.delay}s;`;
      layer.appendChild(c);
    });
    document.body.appendChild(layer);
  }

  // Rain drops
  if (['rain','drizzle','thunderstorm'].includes(cond)) {
    const layer = document.createElement('div');
    layer.className = 'rain-layer';
    const count = cond === 'thunderstorm' ? 120 : 80;
    for (let i = 0; i < count; i++) {
      const d = document.createElement('div');
      d.className = 'raindrop';
      d.style.cssText = `
        left:${Math.random()*100}vw;
        height:${Math.random()*50+30}px;
        animation-duration:${Math.random()*0.5+0.5}s;
        animation-delay:${Math.random()*2}s;
        opacity:${Math.random()*0.5+0.3};
      `;
      layer.appendChild(d);
    }
    document.body.appendChild(layer);
  }

  // Lightning
  if (cond === 'thunderstorm') {
    const flash = document.createElement('div');
    flash.className = 'lightning-overlay';
    document.body.appendChild(flash);
  }

  // Snow
  if (cond === 'snow') {
    const chars = ['❄','❅','·','•','❆'];
    for (let i = 0; i < 55; i++) {
      const f = document.createElement('div');
      f.className = 'snowflake';
      f.textContent = chars[Math.floor(Math.random()*chars.length)];
      f.style.cssText = `
        left:${Math.random()*100}vw;
        top:-20px;
        font-size:${Math.random()*12+8}px;
        animation-duration:${Math.random()*6+6}s;
        animation-delay:${Math.random()*10}s;
      `;
      document.body.appendChild(f);
    }
  }

  // Fog
  if (['mist','fog','haze','smoke','dust'].includes(cond)) {
    const fog = document.createElement('div');
    fog.className = 'fog-layer';
    document.body.appendChild(fog);
  }

  // Auto-refresh every 10 minutes
  setInterval(() => {
    fetch('/api/weather')
      .then(r => r.json())
      .then(data => {
        if (!data.success) return;
        const c = data.current;
        const el = document.getElementById('current-temp');
        if (el) {
          el.style.transition = 'opacity 0.3s';
          el.style.opacity = 0;
          setTimeout(() => {
            el.textContent = c.temp + '°C';
            el.style.opacity = 1;
          }, 300);
        }
        const upd = document.getElementById('weather-updated');
        if (upd) upd.textContent = 'Last updated: ' + data.local_time;
      })
      .catch(() => {});
  }, 600000);

});
