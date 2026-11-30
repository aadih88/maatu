document.getElementById('brandMarkHome').innerHTML = icon('headphones', 24);
document.getElementById('brandMarkFooter').innerHTML = icon('headphones', 20);
document.getElementById('iconHeaderCta').innerHTML = icon('arrowRight', 15);
document.getElementById('iconHeroArrow').innerHTML = icon('arrowRight', 17);
document.getElementById('iconFeaturedArrow').innerHTML = icon('arrowRight', 16);
document.getElementById('iconClosingArrow').innerHTML = icon('arrowRight', 16);
document.getElementById('trustHeadphones').innerHTML = icon('headphones', 16);
document.getElementById('trustChat').innerHTML = icon('messageCircle', 16);
document.getElementById('trustSparkle').innerHTML = icon('sparkle', 16);
document.getElementById('stepIconListen').innerHTML = icon('headphones', 22);
document.getElementById('stepIconUnderstand').innerHTML = icon('messageCircle', 21);
document.getElementById('stepIconSay').innerHTML = icon('mic', 21);

const heroBars = document.getElementById('heroWaveBars');
const barHeights = [18, 34, 52, 28, 45, 66, 32, 50, 22, 40, 60, 26, 48, 20];
heroBars.innerHTML = barHeights.map((h) => `<i style="height:${h}px;"></i>`).join('');

function escapeHtml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

async function renderFeatured() {
  const res = await fetch('/api/lessons');
  const lessons = (await res.json()).filter((l) => l.type === 'phrase').slice(0, 3);
  const grid = document.getElementById('featuredGrid');
  grid.innerHTML = lessons.map((l) => `
    <a class="featured-card" href="/lesson.html?id=${l.id}">
      <div class="featured-card-top"><span class="featured-label">${escapeHtml(l.category.toUpperCase())}</span></div>
      <div class="featured-script" lang="kn">${escapeHtml(l.kannada || '')}</div>
      <div class="featured-card-bottom"><span><strong>${escapeHtml(l.title)}</strong><small>${escapeHtml(l.description)}</small></span><span class="round-arrow">${icon('arrowRight', 15)}</span></div>
    </a>
  `).join('');
}
renderFeatured();
