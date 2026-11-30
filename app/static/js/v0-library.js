document.getElementById('brandMarkHome').innerHTML = icon('headphones', 24);
document.getElementById('brandMarkFooter').innerHTML = icon('headphones', 20);
document.getElementById('iconHeaderCta').innerHTML = icon('arrowRight', 15);
document.getElementById('iconSearch').innerHTML = icon('search', 16);
document.getElementById('iconEmptySearch').innerHTML = icon('search', 21);
document.getElementById('iconFootnote').innerHTML = icon('sparkle', 15);
document.getElementById('iconFooterArrow').innerHTML = icon('arrowRight', 14);

function escapeHtml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

let allLessons = [];
let search = '';

const GROUPS = [
  { key: 'aditya', title: 'Starter pack', sub: 'Recorded by Aditya' },
  { key: 'mother', title: "From my mother's kitchen", sub: "Recorded by Aditya's mother" },
  { key: 'you', title: 'Try it yourself', sub: 'Your own test recordings' },
];

function speakerName(speaker) {
  if (speaker === 'mother') return "Aditya's mother";
  if (speaker === 'you') return 'you';
  return 'Aditya';
}

function consentFooter(speaker) {
  if (speaker === 'you') return 'Your own test recording.';
  return `Recorded by ${escapeHtml(speakerName(speaker))}. Speaker consent on file.`;
}

function lessonCard(l) {
  return `
    <a class="lesson-card" href="/lesson.html?id=${l.id}" aria-label="Open lesson: ${escapeHtml(l.title)}">
      <div class="lesson-art">
        <span class="lesson-category">${escapeHtml(l.category)}</span>
        ${l.kannada ? `<span class="lesson-art-script" lang="kn">${escapeHtml(l.kannada)}</span>` : `<span class="lesson-art-script">${icon('headphones', 28)}</span>`}
        <span class="lesson-audio-badge ${l.has_audio ? 'has-audio' : 'no-audio'}">${l.has_audio ? 'has audio here' : 'no audio in this copy'}</span>
      </div>
      <div class="lesson-card-body">
        <h3>${escapeHtml(l.title)}</h3>
        <p>${escapeHtml(l.description)}</p>
        <div class="lesson-card-footer"><span class="lesson-transliteration" lang="kn">${escapeHtml(l.roman || '')}</span><span class="lesson-open">${icon('arrowRight', 14)}</span></div>
        <div class="lesson-consent-line">${consentFooter(l.speaker)}</div>
      </div>
    </a>
  `;
}

function matchesSearch(l) {
  const text = `${l.title} ${l.kannada || ''} ${l.roman || ''} ${l.description}`.toLowerCase();
  return text.includes(search.toLowerCase());
}

function render() {
  const visible = allLessons.filter(matchesSearch);
  document.getElementById('lessonCount').textContent = `${visible.length} lesson${visible.length === 1 ? '' : 's'}`;

  const container = document.getElementById('libraryGroups');
  container.innerHTML = GROUPS.map((g) => {
    const items = visible.filter((l) => l.speaker === g.key);
    if (items.length === 0) return '';
    return `
      <div class="library-group">
        <div class="library-group-head"><h3>${escapeHtml(g.title)}</h3><span class="library-group-sub">${escapeHtml(g.sub)}</span></div>
        <div class="lesson-grid">${items.map(lessonCard).join('')}</div>
      </div>
    `;
  }).join('');

  document.getElementById('emptyLessons').hidden = visible.length > 0;
  container.hidden = visible.length === 0;
}

document.getElementById('searchInput').addEventListener('input', (e) => { search = e.target.value; render(); });

async function load() {
  const res = await fetch('/api/lessons');
  allLessons = await res.json();
  render();
}
load();
