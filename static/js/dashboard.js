/* =====================================================================
   SuperGiros - SIG (Fase 5): lógica de la vista dashboard.html
   Se invoca desde app.js mediante window.initDashboardSIG().
   Reutiliza apiGet / apiPost / Swal definidos globalmente en app.js.
   ===================================================================== */
(function () {
    'use strict';

    const COLORS = {
        azulOscuro: '#27368C', azulMedio: '#0468BF', azul: '#0367A6',
        azulClaro: '#23A5D9', verde: '#0c9960', ambar: '#d97c00', rojo: '#d93025',
    };
    const FONT = "'Segoe UI', Tahoma, Geneva, Verdana, sans-serif";
    const PLOT_CONFIG = {
        responsive: true,
        displaylogo: false,
        displayModeBar: 'hover',
        modeBarButtonsToRemove: [
            'select2d', 'lasso2d', 'autoScale2d', 'hoverClosestCartesian',
            'hoverCompareCartesian', 'toggleSpikelines', 'hoverClosestPie',
        ],
        toImageButtonOptions: { format: 'png', filename: 'SIG_SuperGiros' },
    };
    const ESTADO_COLOR = {
        verificar: COLORS.ambar, operacion: COLORS.azulMedio,
        completado: COLORS.verde, rechazada: COLORS.rojo,
    };

    const $ = (id) => document.getElementById(id);
    const soles = (v) => (v === null || v === undefined || isNaN(v)) ? '--'
        : 'S/ ' + Number(v).toLocaleString('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const pct = (v) => (v === null || v === undefined || isNaN(v)) ? 'N/D' : Number(v).toFixed(2) + '%';
    const setText = (id, t) => { const el = $(id); if (el) el.textContent = t; };

    const GRID = 'rgba(0,0,0,0.06)';
    const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
    const ESTADO_LABEL = { verificar: 'Por verificar', operacion: 'En operación', completado: 'Completado', rechazada: 'Rechazada' };
    const mesLabel = (m) => MESES[parseInt(m.slice(5, 7), 10) - 1] + ' ' + m.slice(0, 4);
    const diaLabel = (f) => f.slice(8, 10) + '/' + f.slice(5, 7) + '/' + f.slice(2, 4);
    const maxPos = (...arrs) => Math.max(1, ...[].concat(...arrs).map(Number).filter(isFinite));

    function nombreCorto(c) {
        const partes = String(c.nombre || '').trim().split(/\s+/).filter(Boolean);
        if (!partes.length) return c.dni || '(sin nombre)';
        return partes.length === 1 ? partes[0] : partes[0] + ' ' + partes[1];
    }

    // Base común: márgenes generosos, leyenda horizontal arriba y ejes con automargin.
    // Ejes/leyenda/margen de "extra" se fusionan con la base (no la reemplazan).
    function layout(extra) {
        const e = extra || {};
        const eje = (o) => Object.assign({ gridcolor: GRID, automargin: true }, o || {});
        const base = {
            paper_bgcolor: 'rgba(0,0,0,0)',
            plot_bgcolor: 'rgba(0,0,0,0)',
            font: { family: FONT, color: '#444', size: 13 },
            hoverlabel: { font: { family: FONT, size: 13 } },
            margin: Object.assign({ t: 45, r: 45, b: 60, l: 60 }, e.margin),
            legend: Object.assign({ orientation: 'h', y: 1.12, x: 0.5, xanchor: 'center', yanchor: 'bottom' }, e.legend),
            xaxis: eje(e.xaxis),
            yaxis: eje(e.yaxis),
        };
        if (e.yaxis2) base.yaxis2 = eje(Object.assign({ showgrid: false }, e.yaxis2));
        const resto = Object.assign({}, e);
        ['margin', 'legend', 'xaxis', 'yaxis', 'yaxis2'].forEach(k => delete resto[k]);
        return Object.assign(base, resto);
    }

    function dibujar(id, data, extra) {
        const el = $(id);
        if (!el) return;
        if (typeof window.Plotly === 'undefined') {
            console.error('[SIG] Plotly no está disponible (falló la carga del CDN/local).');
            el.innerHTML = '<div class="sig-empty"><i class="fas fa-exclamation-triangle"></i><br>No se pudo cargar la librería de gráficos. Recarga la página.</div>';
            return;
        }
        try {
            // Nunca vaciar con innerHTML un div que ya tiene un gráfico: Plotly.react
            // lo daría por dibujado y lo dejaría en blanco. Solo se limpia el aviso "sin datos".
            if (el.querySelector('.sig-empty')) { Plotly.purge(el); el.innerHTML = ''; }
            const p = Plotly.react(el, data, layout(extra), PLOT_CONFIG);
            if (p && p.then) {
                p.then(() => Plotly.Plots.resize(el)).catch(e => console.error('[SIG] Plotly.react falló en #' + id, e));
            }
        } catch (e) {
            console.error('[SIG] Error al dibujar #' + id, e);
            throw e;
        }
    }

    function vacio(id, msg) {
        const el = $(id);
        if (!el) return;
        if (typeof Plotly !== 'undefined') Plotly.purge(el);
        el.innerHTML = `<div class="sig-empty"><i class="fas fa-inbox"></i><br>${msg || 'Sin datos para mostrar'}</div>`;
    }

    async function pedir(url) {
        const res = await fetch(url, { headers: { 'Accept': 'application/json' }, credentials: 'same-origin', cache: 'no-store' });
        if (res.status === 403) {
            const err = new Error('Tu sesión de administrador expiró o no es válida. Inicia sesión nuevamente.');
            err.sesionExpirada = true;
            throw err;
        }
        let r = null;
        try { r = await res.json(); } catch (_) { /* no JSON */ }
        if (!res.ok || !r || !r.success) throw new Error((r && r.message) || 'Error al consultar el SIG (HTTP ' + res.status + ')');
        return r.data;
    }

    function error(e) {
        console.error('[SIG]', e);
        if (e && e.sesionExpirada) {
            return Swal.fire({ title: 'Sesión expirada', text: e.message, icon: 'warning', confirmButtonColor: '#27368C' })
                .then(() => { if (typeof clearSession === 'function') clearSession(); appState.currentPage = null; navigateTo('sesion'); });
        }
        Swal.fire({ title: 'Error', text: e.message || 'No se pudo cargar el reporte.', icon: 'error', confirmButtonColor: '#27368C' });
    }

    function qs(obj) {
        const p = new URLSearchParams();
        Object.keys(obj).forEach(k => { if (obj[k] !== '' && obj[k] !== null && obj[k] !== undefined) p.set(k, obj[k]); });
        const s = p.toString();
        return s ? '?' + s : '';
    }

    // ---------------- Operativo ----------------
    function textoAlcance(d) {
        const f = (x) => x.slice(8, 10) + '/' + x.slice(5, 7) + '/' + x.slice(0, 4);
        const base = 'Cantidad y porcentaje de operaciones por estado. ';
        if (d.periodo === 'dia') return base + 'Día ' + f(d.fecha) + '.';
        if (d.periodo === 'historico') return base + 'Todo el histórico registrado.';
        return base + 'Del ' + f(d.fecha_inicio) + ' al ' + f(d.fecha_fin) + '.';
    }

    function sincronizarPeriodo() {
        const dia = $('op-periodo').value === 'dia';
        $('op-fecha').disabled = !dia;
        const lbl = document.querySelector('label[for="op-fecha"]');
        if (lbl) lbl.classList.toggle('sig-label-disabled', !dia);
    }

    async function cargarOperativo() {
        try {
            const d = await pedir('/api/admin/reportes/operativo' + qs({
                fecha: $('op-fecha').value, estado: $('op-estado').value, tipo: $('op-tipo').value,
                periodo: $('op-periodo').value,
            }));
            if (!$('op-fecha').value) $('op-fecha').value = d.fecha;
            setText('sub-estados', textoAlcance(d));

            setText('kpi-icb', pct(d.icb));
            const alerta = d.alerta_icb;
            const badge = $('badge-icb');
            badge.className = 'status ' + (alerta ? 'failed' : 'completed');
            badge.textContent = (alerta ? 'Fuera de meta' : 'Dentro de meta') + ' (< ' + d.meta_icb + '%)';
            $('card-icb').style.borderLeftColor = alerta ? COLORS.rojo : COLORS.verde;

            setText('kpi-ccd', soles(d.ccd.total));
            setText('kpi-ccd-giro', soles(d.ccd.giro && d.ccd.giro.total));
            setText('kpi-ccd-transf', soles(d.ccd.transferencia && d.ccd.transferencia.total));

            const estados = Object.keys(d.distribucion_estados);
            const valores = estados.map(e => d.distribucion_estados[e]);
            if (!valores.some(v => v > 0)) return vacio('chart-estados', 'Sin transacciones en el alcance seleccionado');
            dibujar('chart-estados', [{
                type: 'pie', hole: 0.55, labels: estados.map(e => ESTADO_LABEL[e] || e), values: valores,
                marker: { colors: estados.map(e => ESTADO_COLOR[e]), line: { color: '#fff', width: 2 } },
                textinfo: 'percent', textposition: 'inside', sort: false, automargin: true,
                hovertemplate: '<b>%{label}</b><br>%{value} operaciones (%{percent})<extra></extra>',
            }], {
                margin: { t: 30, r: 30, b: 30, l: 30 },
                legend: { orientation: 'v', x: 1.02, xanchor: 'left', y: 0.5, yanchor: 'middle' },
                annotations: [{ text: '<b>' + d.total_transacciones + '</b><br>operaciones', showarrow: false,
                                font: { size: 15, color: COLORS.azulOscuro }, x: 0.5, y: 0.5, xref: 'paper', yref: 'paper' }],
            });
        } catch (e) { error(e); }
    }

    // ---------------- Táctico ----------------
    async function cargarTactico() {
        try {
            const d = await pedir('/api/admin/reportes/tactico' + qs({
                dias: $('ta-dias').value, tipo: $('ta-tipo').value, monto_min: $('ta-monto').value,
            }));
            setText('kpi-tpt', soles(d.tpt));
            setText('kpi-icc', pct(d.icc));

            if (!d.total_operaciones) {
                vacio('chart-mcs', 'Sin operaciones completadas en el periodo');
                vacio('chart-pareto', 'Sin operaciones completadas en el periodo');
                return;
            }
            const tipos = ['giro', 'transferencia'];
            const canales = ['Giro', 'Transferencia'];
            const com = tipos.map(t => d.mcs[t].comision), mon = tipos.map(t => d.mcs[t].monto);
            // Comisión (eje izq.) y monto operado (eje der.) en escalas separadas para que
            // el margen de contribución no quede aplastado; cada barra lleva su valor encima.
            dibujar('chart-mcs', [
                { type: 'bar', name: 'Comisión (MCS)', x: canales, y: com, width: 0.35, offset: -0.35,
                  marker: { color: COLORS.azulMedio }, text: com, texttemplate: 'S/ %{y:,.2f}', textposition: 'outside',
                  cliponaxis: false, hovertemplate: '<b>%{x}</b><br>Comisión: S/ %{y:,.2f}<extra></extra>' },
                { type: 'bar', name: 'Monto operado', x: canales, y: mon, yaxis: 'y2', width: 0.35, offset: 0,
                  marker: { color: COLORS.azulClaro }, text: mon, texttemplate: 'S/ %{y:,.2f}', textposition: 'outside',
                  cliponaxis: false, hovertemplate: '<b>%{x}</b><br>Monto operado: S/ %{y:,.2f}<extra></extra>' },
            ], {
                xaxis: { type: 'category', range: [-0.6, 1.6] },
                yaxis: { title: { text: 'Comisión (S/)' }, tickprefix: 'S/ ', range: [0, maxPos(com) * 1.25], color: COLORS.azulMedio },
                yaxis2: { title: { text: 'Monto operado (S/)' }, overlaying: 'y', side: 'right', tickprefix: 'S/ ',
                          range: [0, maxPos(mon) * 1.25], color: '#1485b3' },
                margin: { r: 80 },
            });

            const top = d.top_clientes || [];
            const xs = top.map((_, i) => i);
            const hover = top.map(c => (c.nombre || 'Sin nombre') + (c.dni ? ' (DNI ' + c.dni + ')' : ''));
            dibujar('chart-pareto', [
                { type: 'bar', name: 'Monto operado (S/)', x: xs, y: top.map(c => c.total_monto),
                  marker: { color: COLORS.azulOscuro }, hovertext: hover,
                  customdata: top.map(c => c.cantidad_tx),
                  hovertemplate: '<b>%{hovertext}</b><br>Monto: S/ %{y:,.2f}<br>%{customdata} operaciones<extra></extra>' },
                { type: 'scatter', mode: 'lines+markers', name: '% acumulado', x: xs,
                  y: top.map(c => c.porcentaje_acumulado), yaxis: 'y2', hovertext: hover,
                  line: { color: COLORS.verde }, marker: { color: COLORS.verde },
                  hovertemplate: '<b>%{hovertext}</b><br>Acumulado: %{y:.1f}%<extra></extra>' },
            ], {
                xaxis: { tickmode: 'array', tickvals: xs, ticktext: top.map(nombreCorto), tickangle: -30 },
                yaxis: { title: { text: 'Monto (S/)' }, tickprefix: 'S/ ' },
                yaxis2: { title: { text: '% acumulado' }, overlaying: 'y', side: 'right', range: [0, 105], ticksuffix: '%' },
                margin: { r: 70, b: 90 },
            });
        } catch (e) { error(e); }
    }

    // ---------------- Estratégico ----------------
    async function cargarEstrategico() {
        try {
            const d = await pedir('/api/admin/reportes/estrategico');
            const v = d.variacion_ingresos_pct;
            setText('kpi-cagr', v === null || v === undefined ? 'N/D' : (v > 0 ? '+' : '') + pct(v));
            $('card-cagr').style.borderLeftColor = (v !== null && v < 0) ? COLORS.rojo : COLORS.verde;
            const rc = d.rango_comparado;
            const dm = (f) => f.slice(8, 10) + '/' + f.slice(5, 7);
            setText('kpi-cagr-detalle', rc
                ? 'MTD: ' + dm(rc.actual.desde) + '–' + dm(rc.actual.hasta) + ' vs ' + dm(rc.anterior.desde) + '–' + dm(rc.anterior.hasta)
                : '');
            setText('kpi-tau', pct(d.tau));
            setText('kpi-tau-detalle', d.clientes_activos + ' de ' + d.clientes_registrados + ' clientes activos');

            const s = d.serie_mensual || [];
            if (!s.length) return vacio('chart-mensual', 'Aún no hay historial mensual');
            const meses = s.map(r => mesLabel(r.mes));
            dibujar('chart-mensual', [
                { type: 'scatter', mode: 'lines+markers', fill: 'tozeroy', name: 'Comisiones (S/)',
                  x: meses, y: s.map(r => r.comisiones), line: { color: COLORS.azulMedio }, fillcolor: 'rgba(4,104,191,0.15)',
                  hovertemplate: '<b>%{x}</b><br>Comisiones: S/ %{y:,.2f}<extra></extra>' },
                { type: 'scatter', mode: 'lines+markers', name: 'Volumen operado (S/)', yaxis: 'y2',
                  x: meses, y: s.map(r => r.volumen), line: { color: COLORS.azulClaro },
                  hovertemplate: '<b>%{x}</b><br>Volumen: S/ %{y:,.2f}<extra></extra>' },
            ], {
                xaxis: { type: 'category', tickangle: s.length > 6 ? -30 : 0 },
                yaxis: { title: { text: 'Comisiones (S/)' }, tickprefix: 'S/ ', rangemode: 'tozero' },
                yaxis2: { title: { text: 'Volumen (S/)' }, overlaying: 'y', side: 'right', tickprefix: 'S/ ', rangemode: 'tozero' },
                margin: { r: 80 },
            });
        } catch (e) { error(e); }
    }

    // ---------------- Proyección ----------------
    async function cargarProyeccion() {
        try {
            const alpha = $('pr-alpha').value;
            setText('pr-alpha-val', alpha);
            const d = await pedir('/api/admin/reportes/proyeccion' + qs({ alpha: alpha }));
            setText('kpi-liquidez', soles(d.proyeccion_siguiente_semana));
            if (!d.semanas || !d.semanas.length) return vacio('chart-proyeccion', 'Sin historial semanal de operaciones completadas');
            const sem = d.semanas.map(diaLabel);
            dibujar('chart-proyeccion', [
                { type: 'bar', name: 'Histórico semanal', x: sem, y: d.historico, marker: { color: 'rgba(35,165,217,0.55)' },
                  hovertemplate: 'Semana al %{x}<br>Movido: S/ %{y:,.2f}<extra></extra>' },
                { type: 'scatter', mode: 'lines+markers', name: 'Suavizado exponencial', x: sem, y: d.suavizado, line: { color: COLORS.azulOscuro },
                  hovertemplate: 'Semana al %{x}<br>Suavizado: S/ %{y:,.2f}<extra></extra>' },
                { type: 'scatter', mode: 'lines', name: 'Media móvil', x: sem, y: d.media_movil, connectgaps: false,
                  line: { color: COLORS.verde, dash: 'dot' },
                  hovertemplate: 'Semana al %{x}<br>Media móvil: S/ %{y:,.2f}<extra></extra>' },
            ], {
                xaxis: { type: 'category', tickangle: -30, title: { text: 'Semana (fecha de cierre)' }, nticks: 14 },
                yaxis: { title: { text: 'Monto semanal (S/)' }, tickprefix: 'S/ ' },
                margin: { b: 80 },
            });
        } catch (e) { error(e); }
    }

    // ---------------- Simulador ----------------
    async function simular() {
        const g = parseFloat($('sim-giro').value), t = parseFloat($('sim-transf').value);
        if (isNaN(g) || isNaN(t) || g < 0 || t < 0 || g > 25 || t > 25) {
            return Swal.fire({ title: 'Tasas inválidas', text: 'Ingresa tasas entre 0% y 25%.', icon: 'warning', confirmButtonColor: '#27368C' });
        }
        try {
            const resp = await fetch('/api/admin/reportes/simulacion', {
                method: 'POST', credentials: 'same-origin', cache: 'no-store',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ tasa_giro: g / 100, tasa_transferencia: t / 100, dias: parseInt($('sim-dias').value, 10) }),
            });
            if (resp.status === 403) { const er = new Error('Tu sesión de administrador expiró o no es válida. Inicia sesión nuevamente.'); er.sesionExpirada = true; throw er; }
            const r = await resp.json();
            if (!r.success) throw new Error(r.message);
            const d = r.data;
            setText('sim-actual', soles(d.ingreso_actual));
            setText('sim-proy', soles(d.ingreso_proyectado));
            setText('sim-delta', (d.delta_soles >= 0 ? '+' : '') + soles(d.delta_soles) +
                (d.delta_pct === null ? '' : ' (' + pct(d.delta_pct) + ')'));
            $('card-sim-delta').style.borderLeftColor = d.delta_soles < 0 ? COLORS.rojo : COLORS.verde;

            const cats = ['Giro', 'Transferencia', 'Total'];
            const ya = [d.canales.giro.ingreso_actual, d.canales.transferencia.ingreso_actual, d.ingreso_actual];
            const yp = [d.canales.giro.ingreso_proyectado, d.canales.transferencia.ingreso_proyectado, d.ingreso_proyectado];
            dibujar('chart-simulacion', [
                { type: 'bar', name: 'Ingreso actual', x: cats, y: ya, marker: { color: COLORS.azulClaro },
                  text: ya, texttemplate: 'S/ %{y:,.2f}', textposition: 'outside', cliponaxis: false,
                  hovertemplate: '<b>%{x}</b><br>Actual: S/ %{y:,.2f}<extra></extra>' },
                { type: 'bar', name: 'Ingreso proyectado', x: cats, y: yp, marker: { color: COLORS.azulOscuro },
                  text: yp, texttemplate: 'S/ %{y:,.2f}', textposition: 'outside', cliponaxis: false,
                  hovertemplate: '<b>%{x}</b><br>Proyectado: S/ %{y:,.2f}<extra></extra>' },
            ], {
                barmode: 'group',
                yaxis: { title: { text: 'Comisiones (S/)' }, tickprefix: 'S/ ', range: [0, maxPos(ya, yp) * 1.2] },
            });
        } catch (e) { error(e); }
    }

    // ---------------- Pestañas / exportación ----------------
    const cargadas = {};
    const loaders = { operativo: cargarOperativo, tactico: cargarTactico, estrategico: cargarEstrategico, proyeccion: cargarProyeccion };

    function activarTab(nombre) {
        document.querySelectorAll('.sig-tab').forEach(b => b.classList.toggle('active', b.dataset.sigTab === nombre));
        document.querySelectorAll('.sig-panel').forEach(p => p.classList.toggle('active', p.id === 'sig-panel-' + nombre));
        const abrir = !cargadas[nombre];
        cargadas[nombre] = true;
        if (abrir) loaders[nombre]();
        // Plotly necesita recalcular tamaño cuando el panel pasa de oculto a visible
        [60, 400].forEach(ms => setTimeout(() => {
            if (typeof window.Plotly === 'undefined') return;
            document.querySelectorAll('#sig-panel-' + nombre + ' .sig-chart .js-plotly-plot')
                .forEach(el => { try { Plotly.Plots.resize(el); } catch (e) { console.error('[SIG] resize', e); } });
        }, ms));
    }

    const TAB_TXT = { operativo: 'Operativo', tactico: 'Táctico', estrategico: 'Estratégico', proyeccion: 'Proyección' };
    const esc = (s) => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    const selTxt = (id) => { const el = $(id); return el && el.selectedIndex >= 0 ? el.options[el.selectedIndex].text : ''; };

    function pestanaActiva() {
        const b = document.querySelector('.sig-tab.active');
        return (b && b.dataset.sigTab) || 'operativo';
    }

    // Filtros de la pestaña activa: params para la URL + etiquetas para el resumen del modal.
    function filtrosPestana(tab) {
        const params = {}, etiquetas = [['Pestaña', TAB_TXT[tab] || tab]];
        if (tab === 'operativo') {
            const per = $('op-periodo').value;
            params.periodo = per;
            if (per === 'dia' && $('op-fecha').value) params.fecha = $('op-fecha').value;
            if ($('op-estado').value) params.estado = $('op-estado').value;
            if ($('op-tipo').value) params.tipo = $('op-tipo').value;
            etiquetas.push(['Periodo', per === 'dia' ? ('Día ' + ($('op-fecha').value || 'hoy')) : selTxt('op-periodo')],
                ['Estado', selTxt('op-estado') || 'Todos'], ['Tipo', selTxt('op-tipo') || 'Todos']);
        } else if (tab === 'tactico') {
            params.dias = $('ta-dias').value;
            if ($('ta-tipo').value) params.tipo = $('ta-tipo').value;
            if (parseFloat($('ta-monto').value) > 0) params.monto_min = $('ta-monto').value;
            etiquetas.push(['Periodo', selTxt('ta-dias')], ['Tipo', selTxt('ta-tipo') || 'Todos'],
                ['Monto mín.', 'S/ ' + ($('ta-monto').value || 0)]);
        } else {
            etiquetas.push(['Periodo', 'Histórico completo']);
        }
        return { params, etiquetas };
    }

    async function exportar(formato) {
        const tab = pestanaActiva();
        const { params, etiquetas } = filtrosPestana(tab);
        const FMT = formato.toUpperCase();
        const resumen = etiquetas.map(([k, v]) => '<b>' + esc(k) + ':</b> ' + esc(v)).join(' &middot; ');
        const r = await Swal.fire({
            title: 'Exportar Reporte (' + FMT + ')',
            html:
                '<div style="text-align:left;font-size:14px">' +
                '<div style="background:#F4F6FA;border:1px solid #D9E1F2;border-radius:6px;padding:10px 12px;margin-bottom:12px">' + resumen + '</div>' +
                '<label style="display:block;margin:6px 0"><input type="radio" name="sig-alcance" value="vista" checked> Vista actual con filtros aplicados</label>' +
                '<label style="display:block;margin:6px 0"><input type="radio" name="sig-alcance" value="consolidado"> Reporte Ejecutivo Consolidado (todas las pestañas)</label>' +
                '<label style="display:block;margin:12px 0 0"><input type="checkbox" id="sig-incluir-detalle" checked> Incluir detalle de transacciones</label>' +
                '</div>',
            showCancelButton: true,
            confirmButtonText: 'Descargar ' + FMT,
            cancelButtonText: 'Cancelar',
            confirmButtonColor: '#27368C',
            focusConfirm: false,
            preConfirm: () => ({
                consolidado: document.querySelector('input[name="sig-alcance"]:checked').value === 'consolidado',
                detalle: $('sig-incluir-detalle').checked,
            }),
        });
        if (!r.isConfirmed) return;

        const q = new URLSearchParams(r.value.consolidado ? { dias: $('ta-dias') ? $('ta-dias').value : 30 } : params);
        q.set('alcance', r.value.consolidado ? 'consolidado' : tab);
        if (!q.has('dias')) q.set('dias', $('ta-dias') ? $('ta-dias').value : 30);
        q.set('incluir_detalle', r.value.detalle ? 'true' : 'false');

        Swal.fire({ title: 'Generando ' + FMT + '...', allowOutsideClick: false, showConfirmButton: false, didOpen: () => Swal.showLoading() });
        try {
            const res = await fetch('/api/admin/reportes/exportar/' + formato + '?' + q.toString(), { credentials: 'same-origin' });
            if (res.status === 403) { const er = new Error('Tu sesión de administrador expiró o no es válida. Inicia sesión nuevamente.'); er.sesionExpirada = true; throw er; }
            if (!res.ok) {
                let msg = 'No se pudo generar el archivo.';
                try { msg = (await res.json()).message || msg; } catch (_) { /* respuesta no JSON */ }
                throw new Error(msg);
            }
            const blob = await res.blob();
            const m = /filename="?([^"]+)"?/.exec(res.headers.get('Content-Disposition') || '');
            const a = document.createElement('a');
            a.href = URL.createObjectURL(blob);
            a.download = m ? m[1] : 'SIG_SuperGiros.' + formato;
            document.body.appendChild(a);
            a.click();
            a.remove();
            setTimeout(() => URL.revokeObjectURL(a.href), 1000);
            Swal.close();
        } catch (e) { error(e); }
    }

    window.initDashboardSIG = function () {
        if (!$('sig-panel-operativo')) return;
        Object.keys(cargadas).forEach(k => delete cargadas[k]);

        document.querySelectorAll('.sig-tab').forEach(b => b.addEventListener('click', () => activarTab(b.dataset.sigTab)));
        document.querySelectorAll('[data-sig-export]').forEach(b => b.addEventListener('click', () => exportar(b.dataset.sigExport)));
        $('op-aplicar').addEventListener('click', cargarOperativo);
        $('op-periodo').addEventListener('change', () => { sincronizarPeriodo(); cargarOperativo(); });
        sincronizarPeriodo();
        $('ta-aplicar').addEventListener('click', cargarTactico);
        $('sim-ejecutar').addEventListener('click', simular);
        $('pr-alpha').addEventListener('input', () => setText('pr-alpha-val', $('pr-alpha').value));
        $('pr-alpha').addEventListener('change', cargarProyeccion);
        ['op-estado', 'op-tipo', 'op-fecha'].forEach(id => $(id).addEventListener('change', cargarOperativo));
        ['ta-dias', 'ta-tipo'].forEach(id => $(id).addEventListener('change', cargarTactico));
        $('ta-monto').addEventListener('change', cargarTactico);

        activarTab('operativo');
    };
})();
