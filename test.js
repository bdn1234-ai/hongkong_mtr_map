
// ═══════════════════════════════════════════════════════════════════
// Configuration & Global State
// ═══════════════════════════════════════════════════════════════════
const API = window.location.protocol.startsWith('http') ? window.location.origin : 'http://127.0.0.1:8000';
const COMPARE_COLORS = { bfs: '#ea580c', ucs: '#10b981', greedy: '#8b5cf6', astar: '#2563eb' };
const ALGO_LABELS = { 
  bfs: 'Breadth-First Search', 
  ucs: 'Uniform Cost Search', 
  greedy: 'Greedy Best-First Search', 
  astar: 'A* Search Algorithm' 
};

let state = {
  mode: 'single', // 'single' | 'compare'
  selectedAlgo: 'bfs',
  startStation: null,
  goalStation: null,
  stations: [],
  stationMap: {},
  graphEdges: [],
  lineData: [],
  blockedEdges: [],
  pathLayers: [], // Path line overlays
  networkLayers: [], // Base network edge lines
  markers: {}, // Station L.circleMarker mapping
  activeComparePath: null,
  highlightTimeout: null
};

// ═══════════════════════════════════════════════════════════════════
// Map Setup & Theme Control
// ═══════════════════════════════════════════════════════════════════
const map = L.map('map', { 
  zoomControl: true, 
  attributionControl: false,
  minZoom: 11,
  maxZoom: 15
}).setView([22.335, 114.17], 12);

let tileLayer;
function updateMapTiles(isLight) {
  if (tileLayer) {
    map.removeLayer(tileLayer);
  }
  const url = isLight 
    ? 'https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png'
    : 'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png';
  
  tileLayer = L.tileLayer(url, {
    maxZoom: 19,
    attribution: '© CartoDB'
  }).addTo(map);
}

// Check stored theme or default to light (màu trắng)
const savedTheme = localStorage.getItem('theme') || 'light';
if (savedTheme === 'dark') {
  document.body.classList.add('dark-theme');
  updateMapTiles(false);
} else {
  updateMapTiles(true);
}

function toggleTheme() {
  const isDark = document.body.classList.toggle('dark-theme');
  localStorage.setItem('theme', isDark ? 'dark' : 'light');
  updateMapTiles(!isDark);
  toast(`Switched to ${isDark ? 'Dark' : 'Light'} theme`, 'success');
}

// ═══════════════════════════════════════════════════════════════════
// Utility Functions
// ═══════════════════════════════════════════════════════════════════
function toast(msg, type = 'success') {
  const container = document.getElementById('toast-container');
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  
  const iconMarkup = type === 'success'
    ? `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>`
    : `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>`;
  
  el.innerHTML = `${iconMarkup}<span>${msg}</span>`;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3000);
}

function switchTab(tabId) {
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
  
  document.getElementById(`btn-tab-${tabId}`).classList.add('active');
  document.getElementById(`tab-${tabId}`).classList.add('active');
}

function setLoading(on) {
  const btn = document.getElementById('find-btn');
  btn.classList.toggle('loading', on);
  btn.disabled = on;
}

function clearPathLayers() {
  if (typeof clearActiveAnimations === 'function') {
    clearActiveAnimations();
  }
  state.pathLayers.forEach(l => map.removeLayer(l));
  state.pathLayers = [];
}

function clearNetworkLayers() {
  state.networkLayers.forEach(l => map.removeLayer(l));
  state.networkLayers = [];
}

function enc(s) { return encodeURIComponent(s); }

// ═══════════════════════════════════════════════════════════════════
// Initial Data Fetch
// ═══════════════════════════════════════════════════════════════════
async function loadAll() {
  try {
    const [stRes, grRes, liRes, blRes] = await Promise.all([
      fetch(`${API}/api/stations`),
      fetch(`${API}/api/graph`),
      fetch(`${API}/api/lines`),
      fetch(`${API}/api/blocked`)
    ]);
    
    if (!stRes.ok || !grRes.ok || !liRes.ok || !blRes.ok) {
      throw new Error('Connection failed');
    }

    const stData = await stRes.json();
    const grData = await grRes.json();
    const liData = await liRes.json();
    const blData = await blRes.json();

    state.stations = stData.stations;
    state.stations.sort((a, b) => a.name.localeCompare(b.name));
    state.stationMap = Object.fromEntries(state.stations.map(s => [s.name, s]));
    state.graphEdges = grData.edges;
    state.lineData = liData.lines;
    state.blockedEdges = blData.blocked_edges || [];

    document.getElementById('status-dot').style.background = 'var(--success)';
    document.getElementById('status-text').textContent = `${stData.total} stations · ${grData.total_edges} edges`;

    drawNetwork();
    drawMarkers();
    buildLegend();
    buildBlockedList();
    setupSearch();
  } catch (e) {
    console.error(e);
    toast('Cannot connect to backend server. Run: python backend/main.py', 'error');
    document.getElementById('status-dot').style.background = 'var(--danger)';
    document.getElementById('status-text').textContent = 'Backend Offline';
  }
}

// ═══════════════════════════════════════════════════════════════════
// Draw Network (base graph edges)
// ═══════════════════════════════════════════════════════════════════
function drawNetwork() {
  clearNetworkLayers();
  
  const isEdgeBlocked = (from, to) => {
    return state.blockedEdges.some(e => 
      (e.station_a === from && e.station_b === to) || 
      (e.station_a === to && e.station_b === from)
    );
  };

  state.graphEdges.forEach(edge => {
    const a = state.stationMap[edge.from];
    const b = state.stationMap[edge.to];
    if (!a || !b) return;

    const blocked = isEdgeBlocked(edge.from, edge.to);
    
    const color = blocked ? 'rgba(100, 116, 139, 0.2)' : (edge.color || '#666');
    const poly = L.polyline(
      [[a.lat, a.lng], [b.lat, b.lng]],
      { 
        color, 
        weight: blocked ? 3 : 5, 
        opacity: blocked ? 0.3 : 0.8,
        dashArray: blocked ? '5, 8' : null
      }
    ).addTo(map);

    if (blocked) {
      const dangerPoly = L.polyline(
        [[a.lat, a.lng], [b.lat, b.lng]],
        { 
          color: 'var(--danger)', 
          weight: 4, 
          opacity: 0.8,
          dashArray: '2, 6'
        }
      ).addTo(map);
      state.networkLayers.push(dangerPoly);
    }

    poly.on('mouseover', function() {
      this.setStyle({ weight: blocked ? 4 : 7, opacity: 1 });
    });
    poly.on('mouseout', function() {
      this.setStyle({ weight: blocked ? 3 : 5, opacity: blocked ? 0.3 : 0.8 });
    });
    
    poly.on('click', function(e) {
      showEdgePopup(edge, blocked, e.latlng);
    });

    state.networkLayers.push(poly);
  });
}

function showEdgePopup(edge, blocked, latlng) {
  const container = document.createElement('div');
  container.className = 'edge-popup-container';
  
  container.innerHTML = `
    <div class="edge-popup-title">${edge.from} ↔ ${edge.to}</div>
    <div class="edge-popup-sub">Line: ${edge.line || 'MTR track'} (${edge.cost_km.toFixed(2)} km)</div>
    <div class="popup-actions" style="margin-top: 6px;">
      ${blocked 
        ? `<button class="edge-popup-btn btn-unblock" onclick="blockEdgeAction('${edge.from}', '${edge.to}', 'unblock')">Unblock Section</button>`
        : `<button class="edge-popup-btn btn-block" onclick="blockEdgeAction('${edge.from}', '${edge.to}', 'block')">Block Section</button>`
      }
    </div>
  `;

  L.popup({ maxWidth: 220 })
    .setLatLng(latlng)
    .setContent(container)
    .openOn(map);
}

async function blockEdgeAction(stationA, stationB, action) {
  map.closePopup();
  setLoading(true);
  try {
    const r = await fetch(`${API}/api/${action}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ station_a: stationA, station_b: stationB })
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || 'Request failed');
    
    toast(`${action === 'block' ? 'Blocked' : 'Unblocked'} section: ${stationA} ↔ ${stationB}`, 'success');
    
    state.blockedEdges = data.blocked_edges.map(e => ({ station_a: e[0], station_b: e[1] })) || [];
    
    drawNetwork();
    buildBlockedList();
    
    if (state.startStation && state.goalStation) {
      findPath();
    }
  } catch (e) {
    toast(e.message, 'error');
  } finally {
    setLoading(false);
  }
}

// ── Draw Station Markers ──────────────────────────────────────────
function drawMarkers() {
  Object.values(state.markers).forEach(m => map.removeLayer(m));
  state.markers = {};

  state.stations.forEach(s => {
    if (!s.lat || !s.lng) return;

    const isInterchange = s.lines.length > 1;
    const primaryLineColor = state.lineData.find(l => s.lines.includes(l.name))?.color || '#999';

    const marker = L.circleMarker([s.lat, s.lng], {
      radius: isInterchange ? 6.5 : 4.5,
      weight: isInterchange ? 2.5 : 1.5,
      color: '#ffffff',
      fillColor: primaryLineColor,
      fillOpacity: 1
    }).addTo(map);

    marker.bindTooltip(`${s.name} ${s.name_canto || ''}`, {
      className: 'station-tooltip',
      direction: 'top',
      offset: [0, -5],
      opacity: 0.95
    });

    marker.on('click', () => showStationPopup(s));
    state.markers[s.name] = marker;
  });
}

// ── Station Popup Actions ─────────────────────────────────────────
async function showStationPopup(station) {
  let detail = station;
  try {
    const r = await fetch(`${API}/api/station/${encodeURIComponent(station.name)}`);
    if (r.ok) {
      detail = await r.json();
    }
  } catch (e) {
    console.warn(e);
  }

  const lineTags = (detail.lines || []).map(ln => {
    const color = state.lineData.find(l => l.name === ln)?.color || '#888';
    return `<span class="popup-line-tag" style="background:${color}">${ln}</span>`;
  }).join('');

  const connections = (detail.neighbors || []).map(n => 
    `<span style="color:${n.color}; font-weight:600;">${n.name}</span> (${n.cost_km.toFixed(2)}km)`
  ).join(', ');

  const container = document.createElement('div');
  container.className = 'popup-container';
  container.innerHTML = `
    <div class="popup-header">
      <div class="popup-name">${station.name}</div>
      <div class="popup-canto">${station.name_canto || ''}</div>
      <div class="popup-lines">${lineTags}</div>
    </div>
    <div class="popup-nbrs">
      <strong>Direct connections:</strong><br>${connections || 'None'}
    </div>
    <div class="popup-actions">
      <button class="popup-btn btn-from" onclick="setFromPopup('${station.name}', 'from')">
        Set as Departure
      </button>
      <button class="popup-btn btn-to" onclick="setFromPopup('${station.name}', 'to')">
        Set as Destination
      </button>
    </div>
  `;

  L.popup({ maxWidth: 250 })
    .setLatLng([station.lat, station.lng])
    .setContent(container)
    .openOn(map);

  document.getElementById('map-info').innerHTML = `
    <svg class="icon info-box-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"></path><circle cx="12" cy="10" r="3"></circle></svg>
    <span>
      Selected <strong>${station.name}</strong> (${detail.name_canto || ''})<br>
      Lines: ${(detail.lines || []).join(' · ')} · Connections: ${detail.neighbor_count || 0}
    </span>
  `;
}

function setFromPopup(name, type) {
  map.closePopup();
  setQuickStation(name, type);
}

function highlightMarkerState() {
  resetMarkers();
  
  if (state.startStation) {
    const mk = state.markers[state.startStation];
    if (mk) {
      mk.setStyle({
        radius: 8.5,
        color: '#ffffff',
        fillColor: 'var(--success)',
        weight: 3.5
      });
    }
  }
  if (state.goalStation) {
    const mk = state.markers[state.goalStation];
    if (mk) {
      mk.setStyle({
        radius: 8.5,
        color: '#ffffff',
        fillColor: 'var(--accent-orange)',
        weight: 3.5
      });
    }
  }
}

function resetMarkers() {
  state.stations.forEach(s => {
    const mk = state.markers[s.name];
    if (!mk) return;
    const isInterchange = s.lines.length > 1;
    const primaryLineColor = state.lineData.find(l => s.lines.includes(l.name))?.color || '#999';
    
    mk.setStyle({
      radius: isInterchange ? 6.5 : 4.5,
      weight: isInterchange ? 2.5 : 1.5,
      color: '#ffffff',
      fillColor: primaryLineColor
    });
  });
}

// ── Tab 3: System Lines Highlight ─────────────────────────────────
function buildLegend() {
  const container = document.getElementById('line-legend');
  container.innerHTML = '';
  state.lineData.forEach(line => {
    const row = document.createElement('div');
    row.className = 'legend-row';
    row.innerHTML = `
      <div class="legend-color" style="background:${line.color}"></div>
      <div class="legend-name">${line.name} Line</div>
      <div class="legend-count">${line.station_count} stops</div>
    `;
    row.onclick = () => highlightLine(line.name);
    container.appendChild(row);
  });
}

function highlightLine(lineName) {
  const lineInfo = state.lineData.find(l => l.name === lineName);
  if (!lineInfo) return;

  toast(`Highlighting ${lineName} Line`, 'success');
  clearNetworkLayers();
  
  if (state.highlightTimeout) {
    clearTimeout(state.highlightTimeout);
  }

  state.graphEdges.forEach(edge => {
    const a = state.stationMap[edge.from];
    const b = state.stationMap[edge.to];
    if (!a || !b) return;

    const isThisLine = edge.line === lineName;
    const color = isThisLine ? lineInfo.color : 'rgba(100,100,100,0.1)';
    const weight = isThisLine ? 6 : 2;
    const opacity = isThisLine ? 1 : 0.2;

    const poly = L.polyline(
      [[a.lat, a.lng], [b.lat, b.lng]],
      { 
        color, 
        weight, 
        opacity,
        className: isThisLine ? 'line-highlight-active' : '' 
      }
    ).addTo(map);
    state.networkLayers.push(poly);
  });

  const lineStations = state.stations.filter(s => s.lines.includes(lineName));
  const coords = lineStations.map(s => [s.lat, s.lng]);
  if (coords.length > 1) {
    map.fitBounds(L.latLngBounds(coords), { padding: [50, 50] });
  }

  state.highlightTimeout = setTimeout(() => {
    drawNetwork();
  }, 4000);
}

// ── Tab 2: System Maintenance (Blocked List) ──────────────────────
function buildBlockedList() {
  const container = document.getElementById('blocked-list');
  const resetBtn = document.getElementById('reset-all-btn');
  container.innerHTML = '';
  
  if (state.blockedEdges.length === 0) {
    resetBtn.style.display = 'none';
    container.innerHTML = `
      <div class="empty-state">
        <svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>
        <p>No track blockages active. System is fully operational!</p>
      </div>
    `;
    return;
  }

  resetBtn.style.display = 'flex';
  state.blockedEdges.forEach(edge => {
    const item = document.createElement('div');
    item.className = 'blocked-item';
    
    const fullEdge = state.graphEdges.find(e => 
      (e.from === edge.station_a && e.to === edge.station_b) || 
      (e.from === edge.station_b && e.to === edge.station_a)
    );
    const lineName = fullEdge ? `${fullEdge.line} Line` : 'MTR Line';

    item.innerHTML = `
      <div class="blocked-info">
        <div class="blocked-label">${edge.station_a} ↔ ${edge.station_b}</div>
        <div class="blocked-sub">${lineName} · Maintenance Outage</div>
      </div>
      <button class="unblock-btn" onclick="blockEdgeAction('${edge.station_a}', '${edge.station_b}', 'unblock')">Unblock</button>
    `;
    container.appendChild(item);
  });
}

async function unblockAllEdges() {
  setLoading(true);
  try {
    for (const edge of [...state.blockedEdges]) {
      await fetch(`${API}/api/unblock`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ station_a: edge.station_a, station_b: edge.station_b })
      });
    }
    toast('Unblocked all edges. Original graph restored.', 'success');
    state.blockedEdges = [];
    drawNetwork();
    buildBlockedList();
    if (state.startStation && state.goalStation) {
      findPath();
    }
  } catch (e) {
    toast('Error restoring graph', 'error');
  } finally {
    setLoading(false);
  }
}

// ── Search & Chips Implementation ──────────────────────────────────
function setupSearch() {
  setupSearchInput('start-input', 'start-dropdown', 'start-clear', name => {
    state.startStation = name;
    highlightMarkerState();
  });
  setupSearchInput('goal-input', 'goal-dropdown', 'goal-clear', name => {
    state.goalStation = name;
    highlightMarkerState();
  });

  document.getElementById('swap-btn').onclick = () => {
    [state.startStation, state.goalStation] = [state.goalStation, state.startStation];
    
    const startVal = document.getElementById('start-input').value;
    const goalVal = document.getElementById('goal-input').value;
    document.getElementById('start-input').value = goalVal;
    document.getElementById('goal-input').value = startVal;
    
    document.getElementById('start-clear').style.display = goalVal ? 'flex' : 'none';
    document.getElementById('goal-clear').style.display = startVal ? 'flex' : 'none';
    
    highlightMarkerState();
    
    if (state.startStation && state.goalStation) {
      findPath();
    }
  };
}

function setQuickStation(name, type) {
  if (type === 'from') {
    state.startStation = name;
    document.getElementById('start-input').value = name;
    document.getElementById('start-clear').style.display = 'flex';
  } else {
    state.goalStation = name;
    document.getElementById('goal-input').value = name;
    document.getElementById('goal-clear').style.display = 'flex';
  }
  highlightMarkerState();

  if (state.startStation && state.goalStation) {
    findPath();
  }
}

function clearSearch(type) {
  document.getElementById(`${type}-input`).value = '';
  document.getElementById(`${type}-clear`).style.display = 'none';
  if (type === 'start') {
    state.startStation = null;
  } else {
    state.goalStation = null;
  }
  highlightMarkerState();
  clearPathLayers();
  document.getElementById('results-section').style.display = 'none';
  document.getElementById('compare-section').style.display = 'none';
}

function setupSearchInput(inputId, dropdownId, clearBtnId, onSelect) {
  const input = document.getElementById(inputId);
  const dd = document.getElementById(dropdownId);
  const clearBtn = document.getElementById(clearBtnId);

  input.addEventListener('input', () => {
    const q = input.value.toLowerCase().trim();
    clearBtn.style.display = q ? 'flex' : 'none';
    
    if (!q) { 
      dd.classList.remove('open'); 
      return; 
    }
    
    const filtered = state.stations.filter(s =>
      s.name.toLowerCase().includes(q) ||
      (s.name_canto || '').includes(q)
    ).slice(0, 8);
    
    renderDropdown(filtered, dd, input, clearBtn, onSelect);
  });

  input.addEventListener('focus', () => {
    const q = input.value.toLowerCase().trim();
    if (!q) {
      renderDropdown(state.stations, dd, input, clearBtn, onSelect);
    } else {
      input.dispatchEvent(new Event('input'));
    }
  });

  input.addEventListener('click', () => {
    const q = input.value.toLowerCase().trim();
    if (!q && !dd.classList.contains('open')) {
      renderDropdown(state.stations, dd, input, clearBtn, onSelect);
    }
  });

  document.addEventListener('click', e => {
    if (!input.contains(e.target) && !dd.contains(e.target)) {
      dd.classList.remove('open');
    }
  });
}

function renderDropdown(stations, dd, input, clearBtn, onSelect) {
  dd.innerHTML = '';
  if (!stations.length) { 
    dd.classList.remove('open'); 
    return; 
  }
  
  stations.forEach(s => {
    const item = document.createElement('div');
    item.className = 'dropdown-item';
    
    const dots = (s.lines || []).map(ln => {
      const c = state.lineData.find(l => l.name === ln)?.color || '#999';
      return `<span class="line-dot" style="background:${c}" title="${ln} Line"></span>`;
    }).join('');

    item.innerHTML = `
      <div style="display:flex; align-items:center;">
        <span class="di-name">${s.name}</span>
        <span class="di-canto">${s.name_canto || ''}</span>
      </div>
      <span class="di-lines">${dots}</span>
    `;
    
    item.onclick = () => {
      input.value = s.name;
      clearBtn.style.display = 'flex';
      onSelect(s.name);
      dd.classList.remove('open');
      
      if (s.lat && s.lng) {
        map.flyTo([s.lat, s.lng], 13.5, { duration: 0.8 });
      }
    };
    dd.appendChild(item);
  });
  dd.classList.add('open');
}

// ── Algorithm Select Controls ────────────────────────────────────
function setMode(mode) {
  state.mode = mode;
  document.getElementById('mode-single').classList.toggle('active', mode === 'single');
  document.getElementById('mode-compare').classList.toggle('active', mode === 'compare');

  const cards = document.querySelectorAll('.algo-card');
  if (mode === 'compare') {
    cards.forEach(c => c.classList.add('selected', 'compare-mode'));
  } else {
    cards.forEach(c => {
      c.classList.remove('compare-mode');
      c.classList.toggle('selected', c.dataset.algo === state.selectedAlgo);
    });
  }
  
  if (state.startStation && state.goalStation) {
    findPath();
  }
}

function selectAlgo(algo, el) {
  if (state.mode === 'compare') return;
  state.selectedAlgo = algo;
  document.querySelectorAll('.algo-card').forEach(c => c.classList.remove('selected'));
  el.classList.add('selected');
  
  if (state.startStation && state.goalStation) {
    findPath();
  }
}

// ── Pathfinding Trigger Logic ─────────────────────────────────────
async function findPath() {
  if (!state.startStation || !state.goalStation) {
    toast('Select both departure and destination stations', 'error');
    return;
  }
  if (state.startStation === state.goalStation) {
    toast('Departure and destination must be different', 'error');
    return;
  }

  setLoading(true);
  clearPathLayers();
  highlightMarkerState();

  try {
    if (state.mode === 'compare') {
      await runCompare();
    } else {
      await runSingle();
    }
  } catch (e) {
    toast(`Routing failed: ${e.message}`, 'error');
  } finally {
    setLoading(false);
  }
}

// ── Single Mode Itinerary ──────────────────────────────────────────
async function runSingle() {
  const url = `${API}/api/pathfind?start=${enc(state.startStation)}&goal=${enc(state.goalStation)}&algorithm=${state.selectedAlgo}`;
  const r = await fetch(url);
  const data = await r.json();
  
  if (!r.ok) {
    throw new Error(data.detail || `HTTP ${r.status}`);
  }
  if (!data.found) {
    toast('No path found. Tracks may be blocked!', 'error');
    return;
  }

  drawPathOnMap(data.path_segments, data.path_coords, state.selectedAlgo, data.explored_coords);
  showSingleResult(data);
  fitPath(data.path_coords);
  
  // Update Exploration Ledger
  showExplorationLedger(data.explored, state.selectedAlgo);

  document.getElementById('results-section').style.display = 'block';
  document.getElementById('compare-section').style.display = 'none';
}

// ── Compare Mode 4 Algorithms ──────────────────────────────────────
async function runCompare() {
  const compUrl = `${API}/api/compare?start=${enc(state.startStation)}&goal=${enc(state.goalStation)}`;
  const cRes = await fetch(compUrl);
  const compareData = await cRes.json();
  if (!cRes.ok) throw new Error(compareData.detail);

  const metUrl = `${API}/api/pathfind/metrics?start=${enc(state.startStation)}&goal=${enc(state.goalStation)}`;
  const mRes = await fetch(metUrl);
  const metricsData = await mRes.json();
  if (!mRes.ok) throw new Error(metricsData.detail);

  showCompareResult(compareData, metricsData);

  const astarResult = compareData.results.find(r => r.algorithm_key === 'astar');
  if (astarResult && astarResult.found) {
    drawPathOnMap(astarResult.path_segments, astarResult.path_coords, 'astar', astarResult.explored_coords);
    fitPath(astarResult.path_coords);
    state.activeComparePath = 'astar';
    
    // Update Exploration Ledger with A* by default
    showExplorationLedger(astarResult.explored, 'astar');
  }

  document.getElementById('results-section').style.display = 'none';
// ── Draw Path & Animation Flow ────────────────────────────────────
let animationTimeouts = [];

function clearActiveAnimations() {
  animationTimeouts.forEach(t => clearTimeout(t));
  animationTimeouts = [];
}

function updateMapInfoBoxWithPath(algoKey, cost, stops, isCompareMode = false) {
  const color = COMPARE_COLORS[algoKey] || '#2563eb';
  const algoName = ALGO_LABELS[algoKey] || algoKey.toUpperCase();

  document.getElementById('map-info').innerHTML = `
    <div style="display:flex; align-items:center; gap:8px;">
      <span class="status-dot" style="background:${color}; width:10px; height:10px; box-shadow:0 0 8px ${color}"></span>
      <span>
        Showing route calculated by <strong style="color:${color}">${algoName}</strong><br>
        Distance: <strong>${cost.toFixed(2)} km</strong> · Stops: <strong>${stops} stations</strong>
        ${isCompareMode ? '<br><span style="font-size:10px; color:var(--text-muted);">💡 Click another algorithm row on the sidebar to compare route details</span>' : ''}
      </span>
    </div>
  `;
}

function drawPathOnMap(segments, coords, algoKey, exploredCoords = []) {
  clearPathLayers();
  const baseColor = COMPARE_COLORS[algoKey] || '#2563eb';

  if (!exploredCoords || !exploredCoords.length) {
    drawPathLayersInstant(segments, coords, algoKey, exploredCoords);
    return;
  }

  // Sequential AI search animation
  const totalExplored = exploredCoords.length;
  const maxAnimDuration = 900; // max 900ms for node scanning wave
  const delayPerNode = Math.min(20, maxAnimDuration / totalExplored);

  exploredCoords.forEach((coord, index) => {
    const t = setTimeout(() => {
      // 1. Plot the scanning frontier dot in vibrant gold yellow (#ffd700) to stand out
      const frontierMarker = L.circleMarker([coord[0], coord[1]], {
        radius: 7,
        color: '#ffd700',
        weight: 2,
        opacity: 0.9,
        fillColor: '#ffd700',
        fillOpacity: 0.7,
        zIndexOffset: 100
      }).addTo(map);
      state.pathLayers.push(frontierMarker);

      // 2. Transition it to the algorithm's final translucent colored dot
      const tFade = setTimeout(() => {
        map.removeLayer(frontierMarker);
        const idx = state.pathLayers.indexOf(frontierMarker);
        if (idx > -1) state.pathLayers.splice(idx, 1);

        const exploredMarker = L.circleMarker([coord[0], coord[1]], {
          radius: 5.5,
          color: baseColor,
          weight: 1.5,
          opacity: 0.6,
          fillColor: baseColor,
          fillOpacity: 0.25,
          zIndexOffset: 5
        }).addTo(map);
        state.pathLayers.push(exploredMarker);
      }, delayPerNode * 3.5);
      animationTimeouts.push(tFade);

    }, index * delayPerNode);
    animationTimeouts.push(t);
  });

  // Step 2: Draw the final path and start/end markers after scanning wave completes
  const finalDelay = totalExplored * delayPerNode + 80;
  const tFinal = setTimeout(() => {
    // A. Glow underlay
    if (coords && coords.length > 1) {
      const glowLine = L.polyline(coords.map(c => [c[0], c[1]]), {
        color: baseColor,
        weight: 16,
        opacity: 0.22
      }).addTo(map);
      state.pathLayers.push(glowLine);
    }

    // B. Draw final route segments using Outline Border + Solid Color + White Animated Flow overlay
    if (segments && segments.length) {
      segments.forEach(seg => {
        const from = state.stationMap[seg.from];
        const to = state.stationMap[seg.to];
        if (!from || !to) return;
        
        const segmentColor = seg.color || baseColor;
        
        // 1. Dark outline border
        const borderLine = L.polyline([[from.lat, from.lng], [to.lat, to.lng]], {
          color: 'var(--text-primary)',
          weight: 12,
          opacity: 0.8,
          lineCap: 'round',
          lineJoin: 'round'
        }).addTo(map);
        state.pathLayers.push(borderLine);

        // 2. Thick solid colored transit line
        const solidLine = L.polyline([[from.lat, from.lng], [to.lat, to.lng]], {
          color: segmentColor,
          weight: 8,
          opacity: 0.95,
          lineCap: 'round',
          lineJoin: 'round'
        }).addTo(map);
        state.pathLayers.push(solidLine);

        // 3. Thin moving white dashed flow core
        const flowLine = L.polyline([[from.lat, from.lng], [to.lat, to.lng]], {
          color: '#ffffff',
          weight: 3.5,
          opacity: 0.95,
          lineCap: 'round',
          lineJoin: 'round',
          className: 'path-line-active'
        }).addTo(map);
        state.pathLayers.push(flowLine);
      });
    }

    // C. Start & Goal markers
    if (coords && coords.length) {
      const start = coords[0];
      const end = coords[coords.length - 1];
      
      const startMarker = L.circleMarker([start[0], start[1]], {
        radius: 9,
        color: '#ffffff',
        fillColor: 'var(--success)',
        weight: 3.5,
        zIndexOffset: 1000
      }).addTo(map);
      state.pathLayers.push(startMarker);

      const goalMarker = L.circleMarker([end[0], end[1]], {
        radius: 9,
        color: '#ffffff',
        fillColor: 'var(--accent-orange)',
        weight: 3.5,
        zIndexOffset: 1000
      }).addTo(map);
      state.pathLayers.push(goalMarker);
    }

    // D. Update Map Info Box
    const stopsCount = coords ? coords.length : 0;
    let totalKm = 0;
    if (segments && segments.length) {
      segments.forEach(s => totalKm += (s.cost_km || 0));
    }
    updateMapInfoBoxWithPath(algoKey, totalKm, stopsCount, state.mode === 'compare');

  }, finalDelay);
  animationTimeouts.push(tFinal);
}

function drawPathLayersInstant(segments, coords, algoKey, exploredCoords = []) {
  const baseColor = COMPARE_COLORS[algoKey] || '#2563eb';
  
  if (exploredCoords && exploredCoords.length) {
    exploredCoords.forEach(coord => {
      if (coords && coords.length > 1) {
        const start = coords[0], end = coords[coords.length - 1];
        if ((coord[0] === start[0] && coord[1] === start[1]) || 
            (coord[0] === end[0] && coord[1] === end[1])) {
          return;
        }
      }
      const exploredMarker = L.circleMarker([coord[0], coord[1]], {
        radius: 5.5,
        color: baseColor,
        weight: 1.5,
        opacity: 0.6,
        fillColor: baseColor,
        fillOpacity: 0.25,
        zIndexOffset: 5
      }).addTo(map);
      state.pathLayers.push(exploredMarker);
    });
  }

  if (coords && coords.length > 1) {
    const glowLine = L.polyline(coords.map(c => [c[0], c[1]]), {
      color: baseColor,
      weight: 16,
      opacity: 0.22
    }).addTo(map);
    state.pathLayers.push(glowLine);
  }

  if (segments && segments.length) {
    segments.forEach(seg => {
      const from = state.stationMap[seg.from];
      const to = state.stationMap[seg.to];
      if (!from || !to) return;
      
      const segmentColor = seg.color || baseColor;
      
      const borderLine = L.polyline([[from.lat, from.lng], [to.lat, to.lng]], {
        color: 'var(--text-primary)',
        weight: 12,
        opacity: 0.8,
        lineCap: 'round',
        lineJoin: 'round'
      }).addTo(map);
      state.pathLayers.push(borderLine);

      const solidLine = L.polyline([[from.lat, from.lng], [to.lat, to.lng]], {
        color: segmentColor,
        weight: 8,
        opacity: 0.95,
        lineCap: 'round',
        lineJoin: 'round'
      }).addTo(map);
      state.pathLayers.push(solidLine);

      const flowLine = L.polyline([[from.lat, from.lng], [to.lat, to.lng]], {
        color: '#ffffff',
        weight: 3.5,
        opacity: 0.95,
        lineCap: 'round',
        lineJoin: 'round',
        className: 'path-line-active'
      }).addTo(map);
      state.pathLayers.push(flowLine);
    });
  }

  if (coords && coords.length) {
    const start = coords[0];
    const end = coords[coords.length - 1];
    
    const startMarker = L.circleMarker([start[0], start[1]], {
      radius: 9,
      color: '#ffffff',
      fillColor: 'var(--success)',
      weight: 3.5,
      zIndexOffset: 1000
    }).addTo(map);
    state.pathLayers.push(startMarker);

    const goalMarker = L.circleMarker([end[0], end[1]], {
      radius: 9,
      color: '#ffffff',
      fillColor: 'var(--accent-orange)',
      weight: 3.5,
      zIndexOffset: 1000
    }).addTo(map);
    state.pathLayers.push(goalMarker);
  }

  // Update Map Info Box
  const stopsCount = coords ? coords.length : 0;
  let totalKm = 0;
  if (segments && segments.length) {
    segments.forEach(s => totalKm += (s.cost_km || 0));
  }
  updateMapInfoBoxWithPath(algoKey, totalKm, stopsCount, state.mode === 'compare');
}

function fitPath(coords) {
  if (!coords || coords.length < 2) return;
  const bounds = L.latLngBounds(coords.map(c => [c[0], c[1]]));
  map.fitBounds(bounds, { padding: [60, 60] });
}

// ── Single Result Panel Render ────────────────────────────────────
function showSingleResult(data) {
  const badge = document.getElementById('result-algo-badge');
  badge.textContent = ALGO_LABELS[data.algorithm_key] || data.algorithm_key.toUpperCase();
  badge.style.borderColor = COMPARE_COLORS[data.algorithm_key];
  badge.style.color = COMPARE_COLORS[data.algorithm_key];

  const statsEl = document.getElementById('result-stats');
  const isOptimal = data.algorithm_key === 'ucs' || data.algorithm_key === 'astar';
  
  statsEl.innerHTML = `
    <div class="stat-box ${isOptimal ? 'optimal' : ''}">
      <div class="stat-value">${data.cost.toFixed(2)} km</div>
      <div class="stat-label">Distance</div>
    </div>
    <div class="stat-box">
      <div class="stat-value">${data.path_length}</div>
      <div class="stat-label">Stops</div>
    </div>
    <div class="stat-box">
      <div class="stat-value">${data.explored_count}</div>
      <div class="stat-label">Explored</div>
    </div>
    <div class="stat-box">
      <div class="stat-value" style="color: var(--accent); font-size:14px; font-weight:700;">${data.execution_time_ms ? data.execution_time_ms.toFixed(3) + ' ms' : '–'}</div>
      <div class="stat-label">Speed</div>
    </div>
  `;

  const listEl = document.getElementById('path-list');
  listEl.innerHTML = '';
  
  data.path.forEach((name, i) => {
    const s = state.stationMap[name] || {};
    const step = document.createElement('div');
    step.className = 'path-step';
    step.innerHTML = `
      <div class="path-step-num">${i + 1}</div>
      <div class="path-step-name">${name}</div>
      <div class="path-step-canto">${s.name_canto || ''}</div>
    `;
    step.onclick = () => {
      if (s.lat && s.lng) map.flyTo([s.lat, s.lng], 14.5, { duration: 0.6 });
    };
    listEl.appendChild(step);

    if (i < data.path.length - 1) {
      const seg = data.path_segments?.[i];
      const arrow = document.createElement('div');
      arrow.className = 'path-arrow';
      arrow.innerHTML = `
        <div class="path-arrow-line" style="background:${seg?.color || 'var(--border-hi)'}"></div>
        <div class="path-arrow-dist">${seg?.cost_km ? seg.cost_km.toFixed(2) + 'km' : '–'}</div>
      `;
      listEl.appendChild(arrow);
    }
  });

  toast(`Found path: ${data.cost.toFixed(2)} km stop count: ${data.path_length} (${data.execution_time_ms.toFixed(2)}ms)`, 'success');
}

// ── Compare Result Panel Render ───────────────────────────────────
function showCompareResult(compareData, metricsData) {
  const grid = document.getElementById('compare-grid');
  const tabs = document.getElementById('compare-tabs');
  grid.innerHTML = '';
  tabs.innerHTML = '';

  const metricsMap = Object.fromEntries((metricsData.metrics || []).map(m => [m.algorithm_key, m]));
  const maxExplored = Math.max(...(metricsData.metrics || []).map(m => m.explored_count || 0));
  const maxTime = Math.max(...(metricsData.metrics || []).map(m => m.execution_time_ms || 0));
  const maxCost = Math.max(...(compareData.results || []).map(r => r.cost || 0));

  const ORDER = ['bfs', 'ucs', 'greedy', 'astar'];
  
  ORDER.forEach(key => {
    const r = compareData.results.find(res => res.algorithm_key === key);
    const m = metricsMap[key] || {};
    if (!r) return;

    const color = COMPARE_COLORS[key];
    const isOpt = m.is_optimal;

    const exploredPct = maxExplored > 0 ? ((m.explored_count || 0) / maxExplored * 100) : 0;
    const timePct = maxTime > 0 ? ((m.execution_time_ms || 0) / maxTime * 100) : 0;
    const costPct = maxCost > 0 ? ((r.cost || 0) / maxCost * 100) : 0;

    const row = document.createElement('div');
    row.className = `compare-algo-row ${state.activeComparePath === key ? 'active-compare' : ''}`;
    row.id = `compare-row-${key}`;

    row.innerHTML = `
      <div class="compare-row-top" style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px;">
        <div class="compare-algo-name" style="font-weight:700; font-size:12px; color:var(--text-primary);">${ALGO_LABELS[key]}</div>
      </div>
      
      <div class="compare-visual-metrics" style="display:flex; flex-direction:column; gap:6px;">
        <!-- Metric 1: Execution Time (Speed) -->
        <div class="compare-metric-group">
          <div style="display:flex; justify-content:space-between; font-size:10px; font-weight:600; color:var(--text-secondary); margin-bottom:2px;">
            <span>Execution Time</span>
            <span style="font-family:var(--font-mono); color:var(--accent); font-weight:700;">⚡ ${m.execution_time_ms ? m.execution_time_ms.toFixed(3) + ' ms' : '–'}</span>
          </div>
          <div class="bar-wrap" style="height:4px; background:rgba(0,0,0,0.03); border-radius:2px; overflow:hidden;">
            <div class="bar-fill" style="width:${timePct}%; height:100%; background:${color}; border-radius:2px;"></div>
          </div>
        </div>

        <!-- Metric 2: Distance (km) -->
        <div class="compare-metric-group">
          <div style="display:flex; justify-content:space-between; font-size:10px; font-weight:600; color:var(--text-secondary); margin-bottom:2px;">
            <span>Path Distance (Stops)</span>
            <span style="font-family:var(--font-mono); color:var(--text-primary); font-weight:700;">${r.found ? r.cost.toFixed(2) + ' km (' + r.path_length + ' stations)' : 'No path found'}</span>
          </div>
          <div class="bar-wrap" style="height:4px; background:rgba(0,0,0,0.03); border-radius:2px; overflow:hidden;">
            <div class="bar-fill" style="width:${costPct}%; height:100%; background:${color}; border-radius:2px;"></div>
          </div>
        </div>
        
        <!-- Metric 3: Explored Nodes -->
        <div class="compare-metric-group">
          <div style="display:flex; justify-content:space-between; font-size:10px; font-weight:600; color:var(--text-secondary); margin-bottom:2px;">
            <span>Explored Stations</span>
            <span style="font-family:var(--font-mono); color:var(--text-primary); font-weight:700;">${m.explored_count || 0} stations</span>
          </div>
          <div class="bar-wrap" style="height:4px; background:rgba(0,0,0,0.03); border-radius:2px; overflow:hidden;">
            <div class="bar-fill" style="width:${exploredPct}%; height:100%; background:${color}; border-radius:2px;"></div>
          </div>
        </div>
      </div>
    `;

    row.onclick = () => {
      if (!r.found) return;
      
      document.querySelectorAll('.compare-algo-row').forEach(el => el.classList.remove('active-compare'));
      row.classList.add('active-compare');

      drawPathOnMap(r.path_segments, r.path_coords, key, r.explored_coords);
      state.activeComparePath = key;
      
      // Update Exploration Ledger
      showExplorationLedger(r.explored, key);

      document.querySelectorAll('.cpt-btn').forEach(b => b.classList.toggle('active', b.dataset.algo === key));
    };

    grid.appendChild(row);

    const DISPLAY_LABELS = {
      bfs: 'Breadth-First',
      ucs: 'Uniform Cost',
      greedy: 'Greedy Search',
      astar: 'A* Search'
    };

    const tabBtn = document.createElement('button');
    tabBtn.className = `cpt-btn ${key === 'astar' ? 'active' : ''}`;
    tabBtn.dataset.algo = key;
    tabBtn.textContent = DISPLAY_LABELS[key] || key.toUpperCase();
    tabBtn.style.border = `1.5px solid ${color}`;
    tabBtn.style.color = color;
    
    if (key === 'astar') {
      tabBtn.style.background = color;
      tabBtn.style.color = '#ffffff';
    }

    tabBtn.onclick = (e) => {
      e.stopPropagation();
      if (!r.found) return;
      
      document.querySelectorAll('.cpt-btn').forEach(b => {
        const k = b.dataset.algo;
        const col = COMPARE_COLORS[k];
        b.classList.remove('active');
        b.style.background = 'transparent';
        b.style.color = col;
      });
      
      tabBtn.classList.add('active');
      tabBtn.style.background = color;
      tabBtn.style.color = '#ffffff';

      document.querySelectorAll('.compare-algo-row').forEach(el => el.classList.remove('active-compare'));
      document.getElementById(`compare-row-${key}`).classList.add('active-compare');

      drawPathOnMap(r.path_segments, r.path_coords, key, r.explored_coords);
      state.activeComparePath = key;

      // Update Exploration Ledger
      showExplorationLedger(r.explored, key);
    };
    
    tabs.appendChild(tabBtn);
  });

  toast(`Comparison loaded successfully · Optimal path: ${metricsData.best_cost.toFixed(2)} km`, 'success');
}

// ── Exploration Ledger Support Functions ───────────────────────────
function showExplorationLedger(explored, algoKey) {
  const rightPanel = document.getElementById('right-panel');
  if (!explored || !explored.length) {
    rightPanel.style.display = 'none';
    return;
  }

  const color = COMPARE_COLORS[algoKey] || '#2563eb';
  const fullName = ALGO_LABELS[algoKey] || algoKey.toUpperCase();
  
  rightPanel.style.display = 'flex';

  rightPanel.innerHTML = `
    <div class="ledger-header">
      <div class="ledger-title">
        <svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg>
        Exploration Ledger
      </div>
      <div class="ledger-algo-info" style="color:${color}">
        ${fullName}
      </div>
      <div style="font-size:10px; color:var(--text-muted); margin-top:2px;">
        Total Evaluated Stations: <strong>${explored.length}</strong>
      </div>
    </div>
    <div class="ledger-list">
      ${explored.map((name, i) => {
        const s = state.stationMap[name] || {};
        return `
          <div class="ledger-item" onclick="focusLedgerStation('${name}')" onmouseenter="hoverLedgerStation('${name}', true)" onmouseleave="hoverLedgerStation('${name}', false)">
            <span class="ledger-num">${i + 1}</span>
            <span class="ledger-name">${name}</span>
            <span class="ledger-canto">${s.name_canto || ''}</span>
          </div>
        `;
      }).join('')}
    </div>
  `;
}

function focusLedgerStation(name) {
  const s = state.stationMap[name];
  if (s && s.lat && s.lng) {
    map.flyTo([s.lat, s.lng], 14.5, { duration: 0.6 });
  }
}

function hoverLedgerStation(name, isHover) {
  const marker = state.markers[name];
  if (marker) {
    if (isHover) {
      marker.setStyle({
        radius: 12,
        weight: 3.5,
        fillColor: '#ffd700',
        color: '#ff007f'
      });
    } else {
      const start = state.startStation, goal = state.goalStation;
      const isSelected = (name === start || name === goal);
      marker.setStyle({
        radius: isSelected ? 10 : 7,
        weight: isSelected ? 3.5 : 1.5,
        fillColor: isSelected ? (name === start ? 'var(--success)' : 'var(--accent-orange)') : 'var(--bg-card)',
        color: isSelected ? '#ffffff' : '#2563eb'
      });
    }
  }
}

loadAll();
