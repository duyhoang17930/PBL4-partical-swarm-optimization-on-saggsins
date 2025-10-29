def _setup_layout(self,scene,client_id):
        """Tạo layout HTML với 1 panel bên phải, 1 panel bên trái và script di chuyển canvas/controls.
        Now includes:
        - Left panel: node list (id=node-list)
        - Right panel: HTML selects (start-select, end-select), buttons (find/save)
        - Appbar-style header
        - Runner that consumes hidden .vpy-update DIVs, supports data-html and a 'show-route-details' command
        """
        scene.append_to_caption("""
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Segoe+UI:wght@400;700&display=swap');

            :root {
                --side-width: 420px;
                --left-width: 420px;
                --top-offset: 0px;
            }

            body {
                font-family: 'Segoe UI', sans-serif;
                margin: 10px;
                padding: 10px;
                background-color: #1e1e2f;
                color: #fff;
            }

            .appbar {
                grid-column: 1 / -1;
                display: flex;
                align-items: center;
                justify-content: space-between;
                gap: 12px;
                padding: 12px 18px;
                background: linear-gradient(90deg, #3b8dff, #6b35c9);
                color: #fff;
                top: 0;
                z-index: 1000;
                position: sticky;
                border-radius: 8px;
                box-shadow: 0 4px 10px rgba(0, 0, 0, 0.12);
                margin-bottom: 8px;
            }

            .title {
                font-weight: 700;
                font-size: 18px;
                letter-spacing: 0.2px;
            }
                                
            .appbar {
                font-weight: 700;
                font-size: 28px;
                letter-spacing: 0.2px;
            }

            .main-container {
                display: grid;
                grid-template-columns: var(--left-width) 1fr var(--side-width);
                gap: 10px;
                width: 100%;
                margin: 0;
                align-items: start;
            }

            .panel {
                background: rgba(255, 255, 255, 0.03);
                border-radius: 8px;
                padding: 10px;
                color: #fff;
            }

            .left-panel, .side-panel {
                max-height: calc(85vh - var(--top-offset));
                overflow: auto;
                padding-bottom: 12px;
            }

            .panel-title {
                font-weight: 700;
                margin-bottom: 6px;
            }

            .muted {
                opacity: 0.85;
                font-size: 12px;
                color: #ddd;
            }

            .controls-row {
                display: flex;
                gap: 8px;
                align-items: center;
                margin-top: 8px;
            }

            select, button, input[type="checkbox"] {
                padding: 6px 10px;
                border-radius: 6px;
                border: 1px solid rgba(255, 255, 255, 0.1);
                background: rgba(255, 255, 255, 0.06);
                color: #fff;
                font-size: 13px;
            }

            button:hover {
                background: rgba(255, 255, 255, 0.12);
                cursor: pointer;
            }

            #vpython-center canvas {
                width: 100% !important;
                height: calc(90vh - var(--top-offset)) !important;
                display: block;
            }

            .node-item {
                font-size: 13px;
                padding: 6px 4px;
                border-bottom: 1px solid rgba(255, 255, 255, 0.02);
            }

            #route-details {
                background: rgba(255, 255, 255, 0.04);
                border-radius: 6px;
                padding: 8px;
                margin-top: 12px;
            }

            #route-path {
                font-weight: 700;
                color: #3b8dff;
            }

            #last-update {
                font-weight: 600;
                color: #f1c40f;
            }

            .stats-box {
                flex: 1;
                text-align: center;
            }

            .stats-box div:first-child {
                font-weight: 700;
                font-size: 16px;
            }

            .stats-box .muted {
                margin-top: 4px;
            }

            /* Route history table styling */
            #route-history-wrap {
                margin-top: 12px;
                background: rgba(255,255,255,0.02);
                border-radius: 6px;
                padding: 8px;
                max-height:280px;
                overflow:auto;
            }
            #route-history-table th, #route-history-table td {
                color: #fff;
                padding: 6px 8px;
                font-size: 12px;
            }
            #route-history-table tbody tr:hover {
                background: rgba(255,255,255,0.02);
            }
        </style>

        <div class="main-container">
            <div class="appbar">
                <div class="title">MÔ PHỎNG MẠNG SAGSINS</div>
                <div class="muted">Realtime visualization</div>
            </div>

            <!-- Hidden holder for runtime client id; updated by VPython when server assigns an id -->
            <div id="vpy-client-id" style="display:none;">""" + str(client_id) + """</div>

            <!-- LEFT PANEL: node list -->
            <div class="panel left-panel">
                <div class="panel-title">📋 Danh sách Node</div>
                <div id="node-list">--</div>
            </div>

            <!-- CENTER (VPython canvas) -->
            <div id="vpython-center"></div>

            <!-- RIGHT PANEL: controls (HTML) -->
            <div class="panel side-panel">
                <div class="panel-title">🗺️ Tuyến đường</div>

                <div class = "controls-row" style="flex-direction:row; gap:32px;">
                    <div>
                    <div class="muted" style="margin-left:5vh;">Điểm bắt đầu</div>
                    <div class="controls-row" style="margin-left:5vh;">
                        <select id="start-select"><option>Chọn điểm bắt đầu</option></select>
                    </div>
                    </div>
                    <div>
                        <div class="muted">Điểm kết thúc</div>
                        <div class="controls-row">
                            <select id="end-select"><option>Chọn điểm kết thúc</option></select>
                        </div>
                    </div>
                </div>

                <div class="controls-row" style="margin-top:10px;">
                    <button id="btn-find" style="flex:1;">Tìm tuyến</button>
                    <button id="btn-exit" style="flex:1; background:linear-gradient(90deg,#e74c3c,#c0392b);">Thoát</button>
                </div>

                <div id="route-details" style="display:none; margin-top:12px;">
                    <div class="muted">Chi tiết</div>
                    <div style="margin-top:6px;">
                        <div>Độ trễ: <span id="route-delay">--</span></div>
                        <div>Năng lượng: <span id="route-energy">--</span></div>
                        <div>Số hop: <span id="route-hops">--</span></div>
                        <div style="margin-top:6px;">Đường đi: <div id="route-path" style="margin-top:4px; font-weight:600;">--</div></div>
                    </div>
                </div>

                <div style="margin-top:12px;" class="panel-title">📈 Thống kê & Hệ thống</div>
                <div class="muted">Số lượng Node: <span id="node-count">0</span></div>
                <div class="muted" style="margin-top:6px;">Kết nối: <span id="connection-type">HTTP</span></div>
                <div class="muted" style="margin-top:6px;">Cập nhật lần cuối: <span id="last-update">--:--:--</span></div>
                <div style="margin-top:8px;">
                    <label class="muted"><input id="show-labels" type="checkbox" checked style="margin-right:6px;"> Hiển thị tên node</label>
                </div>
                <div style="display:flex; gap:8px; margin-top:10px;">
                    <div style="flex:1; text-align:center;"><div id="routes-found" style="font-weight:700;">0</div><div class="muted">Tuyến đã tìm</div></div>
                    <div style="flex:1; text-align:center;"><div id="avg-delay" style="font-weight:700;">--</div><div class="muted">Độ trễ TB (ms)</div></div>
                </div>

                <!-- Route history (will be updated by VPython via hidden vpy-update DIVs) -->
                <div id="route-history-wrap" class="muted">
                    <div class="panel-title" style="margin-top:6px;">🕘 Lịch sử định tuyến (10 gần nhất)</div>
                    <div id="route-history" style="margin-top:8px;">
                        <div style="font-size:12px;color:#ddd;">Không có lịch sử</div>
                    </div>
                </div>
            </div>
        </div>

        <script>
            function getClientId(){
                try {
                    const el = document.getElementById('vpy-client-id');
                    return (el && el.textContent) ? el.textContent.trim() : '';
                } catch(e){ return ''; }
            }

            // relocate canvas logic (kept)
            function relocateVPythonElements(){ const center = document.getElementById('vpython-center'); if(!center) return; const canvases = Array.from(document.querySelectorAll('canvas')); for(const c of canvases){ if(c.offsetWidth===0&&c.offsetHeight===0) continue; let container=c.closest('div')||c.parentElement; if(container && !center.contains(container)){ try{ center.appendChild(container);}catch(e){} break; } } }
            const observer = new MutationObserver(()=>relocateVPythonElements()); observer.observe(document.body,{childList:true,subtree:true}); setTimeout(relocateVPythonElements,200); setTimeout(relocateVPythonElements,800); setTimeout(relocateVPythonElements,1500);

            // Helper: POST toggle to server when checkbox changed
            (function(){
                try {
                    const el = document.getElementById('show-labels');
                    if(el){
                        el.addEventListener('change', function(evt){
                            const checked = !!evt.target.checked;
                            try {
                                fetch('http://127.0.0.1:5000/toggle_labels', {
                                    method: 'POST',
                                    headers: {'Content-Type':'application/json'},
                                    body: JSON.stringify({ client_id: getClientId(), show: checked })
                                }).catch(()=>{/* silent */});
                            } catch(err){ /* ignore */ }
                        });
                    }
                } catch(err){ /* ignore */ }
            })();

            // runner for vpy-update DIVs (kept)
            (function(){
                const updateObserver = new MutationObserver((mutations)=>{
                    for(const m of mutations){
                        for(const node of m.addedNodes){
                            if(!(node instanceof HTMLElement)) continue;
                            if(node.classList && node.classList.contains('vpy-update')){
                                const target = node.getAttribute('data-target');
                                const value = node.getAttribute('data-value') || '';
                                const isHtml = node.getAttribute('data-html')==='1';
                                if(target==='show-route-details'){
                                    const el = document.getElementById('route-details');
                                    if(el) el.style.display = (value === '1') ? 'block' : 'none';
                                } else if(target === 'show-labels'){
                                    // Sync the checkbox state when VPython pushes updates
                                    try {
                                        const cb = document.getElementById('show-labels');
                                        const val = (value === '1' || value === 'true' || value === 'on');
                                        if(cb) cb.checked = !!val;
                                    } catch(err){ /* ignore */ }
                                 } else {
                                     const elem = document.getElementById(target);
                                     if(elem){
                                         if(isHtml){
                                            // Preserve selection for <select> elements to avoid losing user choice
                                            try {
                                              const tag = elem.tagName && elem.tagName.toLowerCase();
                                              if((target === 'start-select' || target === 'end-select') && tag === 'select'){
                                                const prevVal = elem.value;         // remember current selection
                                                elem.innerHTML = value;            // replace options
                                                // restore previous selection if still present
                                                if(prevVal !== '' && Array.from(elem.options).some(o => o.value === prevVal)){
                                                  elem.value = prevVal;
                                                }
                                              } else {
                                                elem.innerHTML = value;
                                              }
                                            } catch(err){
                                              // fallback to simple replacement on error
                                              elem.innerHTML = value;
                                            }
                                         } else {
                                           elem.textContent = value;
                                         }
                                     }
                                 }
                                 node.remove();
                             }
                         }
                     }
                 });
                 updateObserver.observe(document.body,{childList:true,subtree:true});
             })();

            // UI event handlers: call server endpoints directly
            document.addEventListener('click', function(e){
                if(e.target && e.target.id === 'btn-find'){
                    const s = document.getElementById('start-select').value;
                    const t = document.getElementById('end-select').value;
                    // clear any existing interval
                    try { if(window._routePollInterval) { clearInterval(window._routePollInterval); window._routePollInterval = null; } } catch(_){}

                    // Do one immediate request
                    try {
                        fetch('http://127.0.0.1:5000/route', {
                            method:'POST', headers:{'Content-Type':'application/json'},
                            body: JSON.stringify({start_idx: parseInt(s), end_idx: parseInt(t), client_id: getClientId()})
                        }).then(r=>r.json()).then(data=>{
                            if(data && data.route){
                                document.getElementById('route-path').textContent = (data.route.join(' → '));
                                document.getElementById('route-delay').textContent = ((data.delay||0).toFixed(2))+' ms';
                                document.getElementById('route-hops').textContent = (data.route.length||0);
                                document.getElementById('route-details').style.display='block';
                            }
                            // Notify server to re-emit route_result to websocket clients (VPython)
                            try {
                                fetch('http://127.0.0.1:5000/emit_route', {
                                    method:'POST',
                                    headers:{'Content-Type':'application/json'},
                                    // ask server to emit for the *current* client id read from DOM
                                    body: JSON.stringify({ result: (data || {}), client_id: getClientId() })
                                }).catch(()=>{/* silent */});
                            } catch(err){/* ignore */}
                        }).catch(()=>{ alert('Không thể kết nối server /route'); });
                    } catch(err){ console.error(err); }

                    // Start periodic polling every 2s to keep route up-to-date
                    try {
                        window._routePollInterval = setInterval(function(){
                            const s2 = document.getElementById('start-select').value;
                            const t2 = document.getElementById('end-select').value;
                            try {
                                fetch('http://127.0.0.1:5000/route', {
                                    method:'POST', headers:{'Content-Type':'application/json'},
                                    body: JSON.stringify({start_idx: parseInt(s2), end_idx: parseInt(t2), client_id: getClientId()})
                                }).then(r=>r.json()).then(data=>{
                                    if(data && data.route){
                                        document.getElementById('route-path').textContent = (data.route.join(' → '));
                                        document.getElementById('route-delay').textContent = ((data.delay||0).toFixed(2))+' ms';
                                        document.getElementById('route-hops').textContent = (data.route.length||0);
                                        document.getElementById('route-details').style.display='block';
                                    }
                                    // also ask server to emit to WS clients
                                    try {
                                        fetch('http://127.0.0.1:5000/emit_route', {
                                            method:'POST',
                                            headers:{'Content-Type':'application/json'},
                                            body: JSON.stringify({ result: (data || {}), client_id: getClientId() })
                                        }).catch(()=>{/* silent */});
                                    } catch(err){/* ignore */}
                                }).catch(()=>{ /* silent */ });
                            } catch(err){ /* ignore */ }
                        }, 2000);
                    } catch(err){ console.error('Failed to start route poll interval', err); }
                }

                // Exit button: only close client window / UI. Do NOT call server shutdown.
                if(e.target && e.target.id === 'btn-exit'){
                    if(!confirm('Xác nhận đóng giao diện người dùng?')) return;
                    // clear any polling interval
                    try { if(window._routePollInterval) { clearInterval(window._routePollInterval); window._routePollInterval = null; } } catch(_){}
                    try {
                        // Attempt to close the browser tab/window hosting the UI.
                        try { window.close(); } catch(_){}
                        // As a fallback, hide the UI container to give visual feedback.
                        const center = document.getElementById('vpython-center');
                        if(center) center.style.display = 'none';
                        const panels = document.querySelectorAll('.panel, .appbar');
                        panels.forEach(p => p.style.display = 'none');
                    } catch(err){ console.error(err); alert('Không thể đóng giao diện tự động.'); }
                }

                // ...existing show-labels handler ...
            });
        </script>
    """)