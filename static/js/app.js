/* =====================================================================
   SuperGiros - Lógica de la SPA (Fase 3)
   Refactorizado desde Google Apps Script:
     - google.script.run.X()  ->  fetch() a endpoints REST locales
     - Sesión de servidor      ->  sessionStorage (servidor sin estado)
   ===================================================================== */

// ---------------------------------------------------------------------
// Estado global de la aplicación
// ---------------------------------------------------------------------
const appState = {
    currentPage: null,
    config: {
        tasa_comision_giro: 0.015,
        tasa_comision_transferencia: 0.02,
        whatsappNumber: '51933429201',
    },
};

const PAGINAS_PROTEGIDAS = ['mi-cuenta', 'transferencias', 'giros', 'admin', 'dashboard'];

// ---------------------------------------------------------------------
// Helpers de sesión (sessionStorage)
// ---------------------------------------------------------------------
const SESSION_KEY = 'sg_user';

function getSession() {
    try {
        const raw = sessionStorage.getItem(SESSION_KEY);
        if (!raw) return { success: false };
        const user = JSON.parse(raw);
        return { success: true, ...user };
    } catch (e) {
        return { success: false };
    }
}

function setSession(user) {
    sessionStorage.setItem(SESSION_KEY, JSON.stringify(user));
}

function clearSession() {
    sessionStorage.removeItem(SESSION_KEY);
}

// ---------------------------------------------------------------------
// Helpers HTTP (fetch)
// ---------------------------------------------------------------------
async function apiGet(url) {
    const res = await fetch(url, { headers: { 'Accept': 'application/json' } });
    return res.json();
}

async function apiPost(url, body) {
    const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body || {}),
    });
    return res.json();
}

// ---------------------------------------------------------------------
// Utilidades comunes
// ---------------------------------------------------------------------
function obtenerNombreBanco(codigo) {
    const bancos = {
        bcp: 'BCP', bbva: 'BBVA', interbank: 'Interbank',
        scotiabank: 'Scotiabank', banbif: 'BanBif', otros: 'Otro Banco',
    };
    if (!codigo) return '-';
    return bancos[codigo.toLowerCase()] || codigo;
}

function estadoClass(estado) {
    return {
        completado: 'completed', completada: 'completed',
        operacion: 'processing',
        pendiente: 'pending', verificar: 'pending',
        fallido: 'failed', rechazada: 'failed',
    }[(estado || '').toLowerCase()] || 'pending';
}

// ---------------------------------------------------------------------
// Navegación SPA
// ---------------------------------------------------------------------
function navigateTo(page) {
    if (!page || page === 'index') page = 'index-content';
    if (appState.currentPage === page) return;

    appState.currentPage = page;
    document.getElementById('app-content').innerHTML =
        `<div class="loading"><i class="fas fa-spinner fa-spin"></i> Cargando...</div>`;

    const newUrl = window.location.origin + window.location.pathname + '?page=' + page;
    window.history.pushState({ page }, '', newUrl);

    loadPageContent(page);
}

async function loadPageContent(page) {
    try {
        const res = await fetch('/page/' + page, { headers: { 'Accept': 'text/html' } });
        if (res.status === 403) {
            // Sesión de Flask ausente/expirada aunque sessionStorage diga "admin"
            clearSession();
            updateAuthUI();
            appState.currentPage = null;
            if (typeof Swal !== 'undefined') {
                Swal.fire({ title: 'Sesión expirada', text: 'Inicia sesión nuevamente como administrador.', icon: 'warning', confirmButtonColor: '#27368C' });
            }
            return navigateTo('sesion');
        }
        if (!res.ok) throw new Error('HTTP ' + res.status);
        const html = await res.text();
        document.getElementById('app-content').innerHTML = html;

        // Inicializar la lógica específica de la página
        setTimeout(() => runPageInit(page), 50);
        updateAuthUI();
    } catch (error) {
        document.getElementById('app-content').innerHTML = `
            <div class="error">
                <i class="fas fa-exclamation-triangle"></i>
                <p>Error al cargar la página. Intenta nuevamente.</p>
                <button onclick="navigateTo('index')" class="btn" style="width:auto;">Volver al Inicio</button>
            </div>`;
        console.error('Error loading page:', error);
    }
}

function runPageInit(page) {
    switch (page) {
        case 'registro': return initRegistroPage();
        case 'sesion': return initSesionPage();
        case 'mi-cuenta': return initMiCuentaPage();
        case 'transferencias': return initTransferenciasPage();
        case 'giros': return initGirosPage();
        case 'admin': return initAdminPage();
        case 'dashboard': return initDashboardPage();
    }
}

// ---------------------------------------------------------------------
// UI según autenticación
// ---------------------------------------------------------------------
function updateAuthUI() {
    const session = getSession();
    const isUser = session.success && session.role === 'user';
    const isAdmin = session.success && session.role === 'admin';

    const set = (id, display) => {
        const el = document.getElementById(id);
        if (el) el.style.display = display;
    };

    if (isUser) {
        set('miCuentaLink', 'block'); set('transferenciasLink', 'block'); set('girosLink', 'block');
        set('adminDashboardLink', 'none'); set('sigDashboardLink', 'none');
        set('logoutBtn', 'block'); set('loginLink', 'none'); set('registerLink', 'none');
    } else if (isAdmin) {
        set('miCuentaLink', 'none'); set('transferenciasLink', 'none'); set('girosLink', 'none');
        set('adminDashboardLink', 'block'); set('sigDashboardLink', 'block');
        set('logoutBtn', 'block'); set('loginLink', 'none'); set('registerLink', 'none');
    } else {
        set('miCuentaLink', 'none'); set('transferenciasLink', 'block'); set('girosLink', 'block');
        set('adminDashboardLink', 'none'); set('sigDashboardLink', 'none');
        set('logoutBtn', 'none'); set('loginLink', 'block'); set('registerLink', 'block');
    }
}

function verificarAcceso(pagina) {
    const session = getSession();
    if (session.success) {
        navigateTo(pagina);
    } else {
        Swal.fire({
            title: 'Inicio de Sesión Requerido',
            text: 'Debes iniciar sesión para acceder a esta función',
            icon: 'warning',
            confirmButtonColor: '#27368C',
        }).then(() => navigateTo('sesion'));
    }
}

function logoutUser(silent) {
    // Cierra también la sesión de Flask (la usa el SIG); un fallo de red no impide salir
    apiPost('/api/logout', {}).catch(() => {});
    clearSession();
    appState.currentPage = null;
    updateAuthUI();
    navigateTo('index');
    if (!silent) {
        Swal.fire({ title: 'Sesión cerrada', text: 'Has cerrado sesión correctamente.', icon: 'success', timer: 1500, showConfirmButton: false });
    }
}

// ---------------------------------------------------------------------
// Timer de inactividad (cierra sesión automáticamente)
// ---------------------------------------------------------------------
let inactivityTimer;
function resetInactivityTimer() {
    if (!getSession().success) return;
    clearTimeout(inactivityTimer);
    const warningTime = 4 * 60 * 1000;   // 4 min -> advertencia
    const logoutTime = 5 * 60 * 1000;    // 5 min -> cierre
    inactivityTimer = setTimeout(() => showInactivityWarning(logoutTime - warningTime), warningTime);
}

function showInactivityWarning(countdown) {
    let timerInterval;
    Swal.fire({
        title: '¿Sigues ahí?',
        html: `Tu sesión se cerrará por inactividad en <strong>${Math.floor(countdown / 1000)}</strong> segundos.`,
        icon: 'warning',
        timer: countdown,
        timerProgressBar: true,
        showCancelButton: true,
        confirmButtonText: 'Permanecer conectado',
        cancelButtonText: 'Cerrar sesión',
        didOpen: () => {
            const el = Swal.getHtmlContainer().querySelector('strong');
            timerInterval = setInterval(() => { el.textContent = Math.ceil(Swal.getTimerLeft() / 1000); }, 200);
        },
        willClose: () => clearInterval(timerInterval),
    }).then((result) => {
        if (result.isConfirmed) resetInactivityTimer();
        else logoutUser(false);
    });
}

// ---------------------------------------------------------------------
// Listeners globales y arranque
// ---------------------------------------------------------------------
function setupEventListeners() {
    // Menú móvil
    const mobileBtn = document.getElementById('mobileBtn');
    if (mobileBtn) {
        mobileBtn.addEventListener('click', () => {
            document.getElementById('navbarLinks').classList.toggle('active');
            document.getElementById('navbarActions').classList.toggle('active');
        });
    }

    // Delegación de clics: navegación SPA, recuperación y modales del footer
    document.addEventListener('click', function (e) {
        const link = e.target.closest('[data-page]');
        if (link) {
            e.preventDefault();
            const page = link.getAttribute('data-page');
            if (PAGINAS_PROTEGIDAS.includes(page)) verificarAcceso(page);
            else navigateTo(page);
            return;
        }

        if (e.target.closest('#forgotPasswordLink')) {
            e.preventDefault();
            if (typeof mostrarRecoveryModal === 'function') mostrarRecoveryModal();
            return;
        }

        if (e.target.closest('#logoutBtn')) {
            e.preventDefault();
            Swal.fire({
                title: '¿Cerrar sesión?',
                text: '¿Estás seguro de que deseas salir de tu cuenta?',
                icon: 'question',
                showCancelButton: true,
                confirmButtonText: 'Sí, cerrar sesión',
                cancelButtonText: 'Cancelar',
            }).then((r) => { if (r.isConfirmed) logoutUser(false); });
            return;
        }

        // Modales del footer (Términos / Privacidad)
        if (e.target.closest('#terms-link')) {
            e.preventDefault();
            const m = document.getElementById('terms-modal'); if (m) m.style.display = 'flex';
        }
        if (e.target.closest('#privacy-link')) {
            e.preventDefault();
            const m = document.getElementById('privacy-modal'); if (m) m.style.display = 'flex';
        }
        if (e.target.classList && e.target.classList.contains('close-btn')) {
            document.querySelectorAll('.modal').forEach(m => { m.style.display = 'none'; });
        }
        ['terms-modal', 'privacy-modal'].forEach(id => {
            const m = document.getElementById(id);
            if (m && e.target === m) m.style.display = 'none';
        });
    });

    // Actividad del usuario para el timer
    ['mousemove', 'click', 'keypress'].forEach(evt => document.addEventListener(evt, resetInactivityTimer));
}

document.addEventListener('DOMContentLoaded', function () {
    setupEventListeners();

    // Cargar configuración (tasas y WhatsApp) desde el backend
    apiGet('/api/configuracion')
        .then(cfg => { appState.config = Object.assign(appState.config, cfg); })
        .catch(() => { /* se usan los valores por defecto */ });

    // Decidir página inicial según sesión y ?page=
    const session = getSession();
    updateAuthUI();

    const urlParams = new URLSearchParams(window.location.search);
    const initialPage = urlParams.get('page');

    if (session.success) {
        resetInactivityTimer();
        if (!initialPage || initialPage === 'index' || initialPage === 'index-content') {
            navigateTo(session.role === 'admin' ? 'admin' : 'mi-cuenta');
        } else {
            navigateTo(initialPage);
        }
    } else {
        if (PAGINAS_PROTEGIDAS.includes(initialPage)) navigateTo('sesion');
        else navigateTo(initialPage || 'index-content');
    }

    window.addEventListener('popstate', function (event) {
        if (event.state && event.state.page) {
            appState.currentPage = null;
            loadPageContent(event.state.page);
        }
    });
});

// =====================================================================
// PÁGINA: REGISTRO
// =====================================================================
function initRegistroPage() {
    const form = document.getElementById('registroForm');
    if (!form) return;

    const dniInput = document.getElementById('DNI');
    if (dniInput) dniInput.addEventListener('input', function () { this.value = this.value.replace(/\D/g, '').substring(0, 8); });
    const celInput = document.getElementById('Celular');
    if (celInput) celInput.addEventListener('input', function () { this.value = this.value.replace(/\D/g, '').substring(0, 9); });

    form.addEventListener('submit', function (e) {
        e.preventDefault();
        const submitBtn = this.querySelector('button[type="submit"]');
        const password = document.getElementById('Contrasena').value;
        const confirmPassword = document.getElementById('confirm_password').value;
        const dni = document.getElementById('DNI').value;
        const celular = document.getElementById('Celular').value;

        if (password.length < 8) return Swal.fire({ title: 'Contraseña Corta', text: 'Debe tener al menos 8 caracteres.', icon: 'warning', confirmButtonColor: '#27368C' });
        if (password !== confirmPassword) return Swal.fire({ title: 'Error', text: 'Las contraseñas no coinciden.', icon: 'error', confirmButtonColor: '#27368C' });
        if (!document.getElementById('terms').checked) return Swal.fire({ title: 'Atención', text: 'Debes aceptar los Términos y Condiciones.', icon: 'info', confirmButtonColor: '#27368C' });
        if (!/^\d{8}$/.test(dni)) return Swal.fire({ title: 'DNI Inválido', text: 'El DNI debe tener 8 dígitos.', icon: 'warning', confirmButtonColor: '#27368C' });
        if (!/^\d{9}$/.test(celular)) return Swal.fire({ title: 'Celular Inválido', text: 'El celular debe tener 9 dígitos.', icon: 'warning', confirmButtonColor: '#27368C' });

        const datos = {
            dni: dni,
            nombre: document.getElementById('Nombre').value,
            apellido_paterno: document.getElementById('Apellido_Paterno').value,
            apellido_materno: document.getElementById('Apellido_Materno').value,
            email: document.getElementById('Email').value,
            celular: celular,
            password: password,
        };

        submitBtn.disabled = true;
        submitBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Registrando...';

        apiPost('/api/registro', datos)
            .then(response => {
                submitBtn.disabled = false;
                submitBtn.innerHTML = '<i class="fas fa-user-plus"></i> Crear Cuenta';
                if (response.success) {
                    Swal.fire({ title: '¡Registro Exitoso!', text: response.message, icon: 'success', confirmButtonColor: '#27368C' })
                        .then(() => navigateTo('sesion'));
                } else {
                    Swal.fire({ title: 'Error en el Registro', text: response.message, icon: 'error', confirmButtonColor: '#27368C' });
                }
            })
            .catch(() => {
                submitBtn.disabled = false;
                submitBtn.innerHTML = '<i class="fas fa-user-plus"></i> Crear Cuenta';
                Swal.fire({ title: 'Error de Comunicación', text: 'No se pudo completar el registro.', icon: 'error', confirmButtonColor: '#27368C' });
            });
    });
}

// Modales de términos (registro)
function mostrarTerminos() { const m = document.getElementById('modalTerminos'); if (m) m.style.display = 'flex'; }
function mostrarPrivacidad() { Swal.fire({ title: 'Política de Privacidad', text: 'Funcionalidad informativa.', icon: 'info', confirmButtonColor: '#27368C' }); }
function cerrarModal() { const m = document.getElementById('modalTerminos'); if (m) m.style.display = 'none'; }
window.mostrarTerminos = mostrarTerminos;
window.mostrarPrivacidad = mostrarPrivacidad;
window.cerrarModal = cerrarModal;

// =====================================================================
// PÁGINA: SESIÓN (login)
// =====================================================================
function initSesionPage() {
    const loginForm = document.getElementById('loginForm');
    if (!loginForm) return;

    const tipoSel = document.getElementById('tipo-documento');
    if (tipoSel) tipoSel.value = 'dni';

    loginForm.addEventListener('submit', function (e) {
        e.preventDefault();
        const submitBtn = this.querySelector('button[type="submit"]');
        const tipoDocumento = document.getElementById('tipo-documento').value;
        const documentoRaw = document.getElementById('documento').value.trim();
        const password = document.getElementById('password').value;

        if (!tipoDocumento || !documentoRaw || !password) {
            return Swal.fire({ title: 'Campos Vacíos', text: 'Por favor, ingresa todos los datos.', icon: 'warning', confirmButtonColor: '#27368C' });
        }

        let documento;
        if (documentoRaw.toLowerCase() === 'admin') {
            documento = 'admin';
        } else {
            documento = documentoRaw.replace(/\D/g, '');
            if (tipoDocumento === 'dni' && documento.length !== 8) {
                return Swal.fire({ title: 'DNI Inválido', text: 'El DNI debe tener 8 dígitos.', icon: 'warning', confirmButtonColor: '#27368C' });
            }
        }

        submitBtn.disabled = true;
        submitBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Ingresando...';

        apiPost('/api/login', { documento: documento, password: password })
            .then(response => {
                submitBtn.disabled = false;
                submitBtn.innerHTML = '<i class="fas fa-sign-in-alt"></i> Ingresar';
                if (response.success) {
                    setSession(response);
                    resetInactivityTimer();
                    Swal.fire({ title: `¡Bienvenido, ${response.nombre || response.dni}!`, text: response.message, icon: 'success', timer: 1800, showConfirmButton: false })
                        .then(() => {
                            updateAuthUI();
                            navigateTo(response.role === 'admin' ? 'admin' : 'mi-cuenta');
                        });
                } else {
                    Swal.fire({ title: 'Error de Autenticación', text: response.message, icon: 'error', confirmButtonColor: '#27368C' });
                }
            })
            .catch(() => {
                submitBtn.disabled = false;
                submitBtn.innerHTML = '<i class="fas fa-sign-in-alt"></i> Ingresar';
                Swal.fire({ title: 'Error de Conexión', text: 'No se pudo conectar con el servidor.', icon: 'error', confirmButtonColor: '#27368C' });
            });
    });
}

// --- Recuperación de contraseña (flujo simplificado: DNI + nueva contraseña) ---
function mostrarRecoveryModal() {
    const modal = document.getElementById('recoveryModal');
    if (!modal) return;
    document.getElementById('recoveryDni').value = '';
    document.getElementById('newPassword').value = '';
    document.getElementById('confirmNewPassword').value = '';
    modal.style.display = 'flex';
}
function cerrarRecoveryModal() {
    const modal = document.getElementById('recoveryModal');
    if (modal) modal.style.display = 'none';
}
function establecerNuevaContrasenaCliente() {
    const dni = document.getElementById('recoveryDni').value.replace(/\D/g, '');
    const newPassword = document.getElementById('newPassword').value;
    const confirmNewPassword = document.getElementById('confirmNewPassword').value;
    const btn = document.getElementById('resetSubmitBtn');

    if (dni.length < 8) return Swal.fire({ title: 'DNI Inválido', text: 'Ingresa un DNI válido (mín. 8 dígitos).', icon: 'warning', confirmButtonColor: '#27368C' });
    if (newPassword.length < 8) return Swal.fire({ title: 'Contraseña Corta', text: 'Debe tener al menos 8 caracteres.', icon: 'warning', confirmButtonColor: '#27368C' });
    if (newPassword !== confirmNewPassword) return Swal.fire({ title: 'Error', text: 'Las contraseñas no coinciden.', icon: 'error', confirmButtonColor: '#27368C' });

    btn.disabled = true;
    btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Restableciendo...';

    apiPost('/api/recuperar', { dni: dni, password: newPassword })
        .then(response => {
            btn.disabled = false;
            btn.innerHTML = '<i class="fas fa-key"></i> Restablecer';
            cerrarRecoveryModal();
            if (response.success) {
                Swal.fire({ title: '¡Éxito!', text: response.message, icon: 'success', confirmButtonColor: '#27368C' });
            } else {
                Swal.fire({ title: 'Error', text: response.message, icon: 'error', confirmButtonColor: '#27368C' });
            }
        })
        .catch(() => {
            btn.disabled = false;
            btn.innerHTML = '<i class="fas fa-key"></i> Restablecer';
            Swal.fire('Error de Conexión', 'No se pudo contactar con el servidor.', 'error');
        });
}
window.mostrarRecoveryModal = mostrarRecoveryModal;
window.cerrarRecoveryModal = cerrarRecoveryModal;
window.establecerNuevaContrasenaCliente = establecerNuevaContrasenaCliente;

// =====================================================================
// PÁGINA: MI CUENTA
// =====================================================================
function initMiCuentaPage() {
    const session = getSession();
    if (!session.success) return navigateTo('sesion');

    function mostrarDatos(u) {
        const set = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val || '-'; };
        set('userName', u.nombre);
        set('userFullName', u.nombreCompleto);
        set('userDni', u.dni);
        set('userEmail', u.email);
        set('userPhone', u.celular);
        set('userRegisterDate', u.fechaRegistro);
    }

    // Datos desde el backend (fuente de verdad), con la sesión como respaldo inmediato
    mostrarDatos(session);
    apiGet('/api/usuarios/' + session.id)
        .then(r => { if (r.success) mostrarDatos(r); })
        .catch(() => {});

    function cargarHistorial() {
        const lista = document.getElementById('transactionsList');
        if (!lista) return;
        lista.innerHTML = `<tr><td colspan="6" style="text-align:center; padding:20px;"><i class="fas fa-spinner fa-spin"></i> Cargando...</td></tr>`;

        apiGet('/api/transacciones/usuario/' + session.id)
            .then(response => {
                const txs = response.transacciones || [];
                appState.transactionData = {};
                if (!txs.length) {
                    lista.innerHTML = `<tr><td colspan="6" style="text-align:center; padding:20px;"><i class="fas fa-inbox"></i><br>No hay transacciones recientes</td></tr>`;
                    return;
                }
                let html = '';
                txs.forEach(t => {
                    appState.transactionData[t.id] = t;
                    const monto = (typeof t.monto === 'number' ? t.monto : parseFloat(t.monto)).toFixed(2);
                    html += `<tr>
                        <td>${t.fecha || 'N/A'}</td>
                        <td><span class="transaction-type ${t.tipo}">${t.tipo}</span></td>
                        <td>${t.destinatario || 'N/A'}</td>
                        <td>S/ ${monto}</td>
                        <td><span class="status ${estadoClass(t.estado)}">${t.estado}</span></td>
                        <td><button class="btn btn-sm" onclick="window.mostrarDetallesTransaccionUsuario('${t.id}')"><i class="fas fa-eye"></i> Ver</button></td>
                    </tr>`;
                });
                lista.innerHTML = html;
            })
            .catch(() => {
                lista.innerHTML = `<tr><td colspan="6" style="text-align:center; color:#d93025;"><i class="fas fa-exclamation-circle"></i><br>Error al cargar historial</td></tr>`;
            });
    }

    function mostrarDetallesTransaccionUsuario(id) {
        const t = appState.transactionData ? appState.transactionData[id] : null;
        if (!t) return Swal.fire('Error', 'Detalles no encontrados.', 'error');
        const total = (parseFloat(t.monto) + parseFloat(t.comision)).toFixed(2);

        document.getElementById('modalTransaccionId').textContent = `#${t.id}`;
        document.getElementById('detalleModalBody').innerHTML = `
            <div class="detail-item"><label>Fecha:</label><span>${t.fecha}</span></div>
            <div class="detail-item"><label>Tipo:</label><span>${t.tipo}</span></div>
            <div class="detail-item"><label>Estado:</label><span class="status ${estadoClass(t.estado)}">${t.estado}</span></div>
            <div class="detail-item"><label>Concepto:</label><span>${t.concepto || '-'}</span></div>
            <hr>
            <h4>Datos del Destinatario</h4>
            <div class="detail-item"><label>Nombre:</label><span>${t.destinatario}</span></div>
            ${t.tipo === 'giro'
                ? `<div class="detail-item"><label>DNI Destino:</label><span>${t.dniDestinatario || '-'}</span></div>`
                : `<div class="detail-item"><label>Banco Destino:</label><span>${obtenerNombreBanco(t.bancoDestino)}</span></div>
                   <div class="detail-item"><label>Cuenta Destino:</label><span>${t.cuentaDestino || '-'}</span></div>`}
            <hr>
            <h4>Montos</h4>
            <div class="detail-item"><label>Monto Base:</label><span>S/ ${parseFloat(t.monto).toFixed(2)}</span></div>
            <div class="detail-item"><label>Comisión:</label><span>S/ ${parseFloat(t.comision).toFixed(2)}</span></div>
            <div class="detail-item" style="font-weight:bold;"><label>Total Pagado:</label><span>S/ ${total}</span></div>
            ${t.comprobanteUrl ? `<div style="margin-top:15px; text-align:center;"><a class="btn" style="width:auto;" href="${t.comprobanteUrl}" target="_blank"><i class="fas fa-file-pdf"></i> Ver Comprobante</a></div>` : ''}
        `;
        document.getElementById('detalleModal').style.display = 'flex';
    }

    window.cargarHistorial = cargarHistorial;
    window.mostrarDetallesTransaccionUsuario = mostrarDetallesTransaccionUsuario;

    cargarHistorial();
}

// =====================================================================
// LÓGICA COMPARTIDA: TRANSFERENCIAS / GIROS
// =====================================================================
function _initFormularioTransaccion(tipo) {
    const session = getSession();
    if (!session.success) { navigateTo('sesion'); return; }

    const tasa = tipo === 'giro'
        ? (appState.config.tasa_comision_giro || 0.015)
        : (appState.config.tasa_comision_transferencia || 0.02);
    const maxMonto = tipo === 'giro' ? 3000 : 5000;

    let datosTx = null;

    // Precargar remitente (solo giros)
    if (tipo === 'giro') {
        const dniRem = document.getElementById('dniRemitente');
        const nomRem = document.getElementById('nombreRemitente');
        if (dniRem) { dniRem.value = session.dni || ''; dniRem.readOnly = true; }
        if (nomRem) { nomRem.value = session.nombreCompleto || ''; nomRem.readOnly = true; }
    }

    function calcularComision() {
        const monto = parseFloat(document.getElementById('monto').value);
        if (!monto || monto < 1) return Swal.fire({ title: 'Monto Inválido', text: 'Ingresa un monto válido (mínimo S/ 1.00).', icon: 'warning', confirmButtonColor: '#27368C' });
        if (monto > maxMonto) return Swal.fire({ title: 'Monto Excedido', text: `El monto máximo es S/ ${maxMonto.toFixed(2)}.`, icon: 'warning', confirmButtonColor: '#27368C' });

        if (tipo === 'transferencia') {
            if (!document.getElementById('bancoDestino').value) return Swal.fire({ title: 'Banco Requerido', text: 'Selecciona un banco de destino.', icon: 'warning', confirmButtonColor: '#27368C' });
            const cuenta = document.getElementById('cuentaDestino').value;
            if (!cuenta || cuenta.length < 8) return Swal.fire({ title: 'Cuenta Inválida', text: 'Ingresa un número de cuenta válido.', icon: 'warning', confirmButtonColor: '#27368C' });
            if (!document.getElementById('nombreDestinatario').value) return Swal.fire({ title: 'Destinatario Requerido', text: 'Ingresa el nombre del destinatario.', icon: 'warning', confirmButtonColor: '#27368C' });
        } else {
            const dniDest = document.getElementById('dniDestinatario').value;
            if (!dniDest || dniDest.length !== 8) return Swal.fire({ title: 'DNI Inválido', text: 'El DNI del destinatario debe tener 8 dígitos.', icon: 'warning', confirmButtonColor: '#27368C' });
            if (!document.getElementById('nombreDestinatario').value) return Swal.fire({ title: 'Destinatario Requerido', text: 'Ingresa el nombre del destinatario.', icon: 'warning', confirmButtonColor: '#27368C' });
        }

        const comision = monto * tasa;
        const total = monto + comision;
        document.getElementById('montoResumen').textContent = monto.toFixed(2);
        document.getElementById('comisionResumen').textContent = comision.toFixed(2);
        document.getElementById('totalResumen').textContent = total.toFixed(2);
        document.getElementById('resumenComision').style.display = 'block';
        document.getElementById('metodoPagoSection').style.display = 'block';
        document.getElementById('metodoPagoSection').scrollIntoView({ behavior: 'smooth', block: 'start' });
    }

    function seleccionarMetodoPago() {
        document.querySelectorAll('.payment-option').forEach(o => o.classList.remove('selected'));
        this.classList.add('selected');
        const metodo = this.getAttribute('data-method');
        const monto = parseFloat(document.getElementById('monto').value) || 0;
        const total = monto + monto * tasa;

        const yape = document.getElementById('yapePlinSection');
        const tarjeta = document.getElementById('tarjetaSection');
        if (yape) yape.style.display = 'none';
        if (tarjeta) tarjeta.style.display = 'none';

        if (metodo === 'yape' || metodo === 'plin') {
            yape.style.display = 'block';
            document.getElementById('metodoSeleccionado').textContent = metodo === 'yape' ? 'Yape' : 'Plin';
            document.getElementById('appNombre').textContent = metodo === 'yape' ? 'Yape' : 'Plin';
            document.getElementById('montoPago').textContent = total.toFixed(2);
        } else if (metodo === 'tarjeta') {
            tarjeta.style.display = 'block';
        }
    }

    function recolectarDatos(metodo) {
        const monto = parseFloat(document.getElementById('monto').value);
        const comision = monto * tasa;
        const base = {
            id_usuario: session.id,
            tipo: tipo,
            monto: monto,
            comision: comision,
            total: monto + comision,
            concepto: document.getElementById('concepto').value || '',
            metodoPago: metodo,
            remitente_dni: session.dni,
            remitente_nombre: session.nombreCompleto,
            nombreDestinatario: document.getElementById('nombreDestinatario').value,
        };
        if (tipo === 'giro') {
            base.dniDestinatario = document.getElementById('dniDestinatario').value;
            base.dniRemitente = document.getElementById('dniRemitente').value;
            base.nombreRemitente = document.getElementById('nombreRemitente').value;
        } else {
            base.bancoDestino = document.getElementById('bancoDestino').value;
            base.cuentaDestino = document.getElementById('cuentaDestino').value;
        }
        return base;
    }

    function validarTarjeta() {
        const num = (document.getElementById('numeroTarjeta').value || '').replace(/\s/g, '');
        const fecha = document.getElementById('fechaVencimiento').value;
        const cvv = document.getElementById('cvv').value;
        const nombre = document.getElementById('nombreTarjeta').value;
        if (num.length < 16) { Swal.fire({ title: 'Tarjeta Inválida', text: 'Número de tarjeta inválido.', icon: 'warning', confirmButtonColor: '#27368C' }); return false; }
        if (!fecha || fecha.length !== 5) { Swal.fire({ title: 'Fecha Inválida', text: 'Formato MM/AA.', icon: 'warning', confirmButtonColor: '#27368C' }); return false; }
        if (!cvv || cvv.length !== 3) { Swal.fire({ title: 'CVV Inválido', text: 'CVV de 3 dígitos.', icon: 'warning', confirmButtonColor: '#27368C' }); return false; }
        if (!nombre) { Swal.fire({ title: 'Nombre Requerido', text: 'Ingresa el nombre de la tarjeta.', icon: 'warning', confirmButtonColor: '#27368C' }); return false; }
        return true;
    }

    function mostrarConfirmacionModal(datos) {
        const detalles = document.getElementById('confirmacionDetalles');
        const lineaDestino = tipo === 'giro'
            ? `<div style="display:flex; justify-content:space-between;"><strong>DNI Destinatario:</strong><span>${datos.dniDestinatario}</span></div>`
            : `<div style="display:flex; justify-content:space-between;"><strong>Banco:</strong><span>${obtenerNombreBanco(datos.bancoDestino)}</span></div>
               <div style="display:flex; justify-content:space-between;"><strong>Cuenta:</strong><span>${datos.cuentaDestino}</span></div>`;
        detalles.innerHTML = `
            <div style="background:#f8f9fa; padding:15px; border-radius:8px; display:grid; gap:8px;">
                <div style="display:flex; justify-content:space-between;"><strong>Destinatario:</strong><span>${datos.nombreDestinatario}</span></div>
                ${lineaDestino}
                <div style="display:flex; justify-content:space-between;"><strong>Monto:</strong><span>S/ ${datos.monto.toFixed(2)}</span></div>
                <div style="display:flex; justify-content:space-between;"><strong>Comisión:</strong><span>S/ ${datos.comision.toFixed(2)}</span></div>
                <hr>
                <div style="display:flex; justify-content:space-between; font-weight:bold;"><strong>Total a pagar:</strong><span>S/ ${datos.total.toFixed(2)}</span></div>
                <div style="display:flex; justify-content:space-between;"><strong>Método:</strong><span>${datos.metodoPago.toUpperCase()}</span></div>
            </div>`;
        document.getElementById('confirmacionModal').style.display = 'flex';
    }

    // Registra la transacción en el backend y abre WhatsApp con el enlace devuelto
    function registrarTransaccion(datos) {
        Swal.fire({ title: 'Registrando Transacción...', text: 'Preparando tu solicitud.', icon: 'info', allowOutsideClick: false, didOpen: () => Swal.showLoading() });
        apiPost('/api/transacciones', datos)
            .then(response => {
                Swal.close();
                if (!response.success) return Swal.fire('Error de Registro', response.message, 'error');
                if (response.whatsappUrl) window.open(response.whatsappUrl, '_blank');
                Swal.fire({
                    title: '¡Solicitud Registrada!',
                    html: `Tu ${tipo} se registró con ID <strong>#${response.idTransaccion}</strong> (estado: <em>verificar</em>).<br>
                           Se abrió WhatsApp para que envíes el comprobante al administrador.`,
                    icon: 'success',
                    confirmButtonText: 'Ir a Mi Cuenta',
                    confirmButtonColor: '#27368C',
                }).then(() => navigateTo('mi-cuenta'));
            })
            .catch(() => { Swal.close(); Swal.fire('Error de Conexión', 'No se pudo registrar la transacción.', 'error'); });
    }

    function confirmarPago() {
        const seleccion = document.querySelector('.payment-option.selected');
        if (!seleccion) return Swal.fire({ title: 'Método de Pago', text: 'Selecciona un método de pago.', icon: 'warning', confirmButtonColor: '#27368C' });
        const metodo = seleccion.getAttribute('data-method');
        datosTx = recolectarDatos(metodo);

        if (metodo === 'tarjeta') {
            if (!validarTarjeta()) return;
            mostrarConfirmacionModal(datosTx);
        } else if (metodo === 'yape' || metodo === 'plin') {
            mostrarConfirmacionModal(datosTx);
        } else {
            // WhatsApp: registrar directamente
            registrarTransaccion(datosTx);
        }
    }

    // Confirmación final desde el modal (yape/plin/tarjeta)
    window.confirmarTransaccionFinal = function () {
        cerrarConfirmacionModal();
        if (datosTx) registrarTransaccion(datosTx);
    };
    window.cerrarConfirmacionModal = cerrarConfirmacionModal;

    // Listeners
    document.getElementById('calcularComisionBtn').addEventListener('click', calcularComision);
    document.querySelectorAll('.payment-option').forEach(o => o.addEventListener('click', seleccionarMetodoPago));
    document.getElementById('confirmarPagoBtn').addEventListener('click', confirmarPago);

    const cuenta = document.getElementById('cuentaDestino');
    if (cuenta) cuenta.addEventListener('input', function () { this.value = this.value.replace(/\D/g, ''); });
    const dniDest = document.getElementById('dniDestinatario');
    if (dniDest) dniDest.addEventListener('input', function () { this.value = this.value.replace(/\D/g, '').substring(0, 8); });
}

function cerrarConfirmacionModal() {
    const m = document.getElementById('confirmacionModal');
    if (m) m.style.display = 'none';
}
function formatearNumeroTarjeta(input) {
    let v = input.value.replace(/\D/g, '').replace(/(\d{4})/g, '$1 ').trim();
    input.value = v.substring(0, 19);
}
function formatearFechaVencimiento(input) {
    let v = input.value.replace(/\D/g, '');
    if (v.length >= 2) v = v.substring(0, 2) + '/' + v.substring(2, 4);
    input.value = v.substring(0, 5);
}
window.formatearNumeroTarjeta = formatearNumeroTarjeta;
window.formatearFechaVencimiento = formatearFechaVencimiento;

function initTransferenciasPage() { _initFormularioTransaccion('transferencia'); }
function initGirosPage() { _initFormularioTransaccion('giro'); }

// =====================================================================
// PÁGINA: ADMIN
// =====================================================================
function initAdminPage() {
    const session = getSession();
    if (!session.success || session.role !== 'admin') {
        Swal.fire({ title: 'Acceso Denegado', text: 'Se requiere ser Administrador.', icon: 'error', confirmButtonColor: '#27368C' });
        return navigateTo('sesion');
    }

    let transaccionesData = [];

    function esCompletadaHoy(t) {
        if ((t.estado || '').toLowerCase() !== 'completado') return false;
        const hoy = new Date();
        const dd = String(hoy.getDate()).padStart(2, '0');
        const mm = String(hoy.getMonth() + 1).padStart(2, '0');
        const yyyy = hoy.getFullYear();
        return (t.fecha || '').substring(0, 10) === `${dd}/${mm}/${yyyy}`;
    }

    function cargarTransacciones() {
        const lista = document.getElementById('adminTransactionsList');
        lista.innerHTML = `<tr><td colspan="8" style="text-align:center; padding:20px;"><i class="fas fa-spinner fa-spin"></i> Cargando...</td></tr>`;
        apiGet('/api/admin/transacciones')
            .then(response => {
                if (!response.success) { Swal.fire('Error', response.message || 'No se pudieron cargar.', 'error'); return; }
                transaccionesData = response.transacciones || [];
                mostrarTransacciones(document.getElementById('filter-estado').value);
            })
            .catch(() => { lista.innerHTML = `<tr><td colspan="8" style="text-align:center; color:#d93025;"><i class="fas fa-exclamation-circle"></i> Error de Conexión</td></tr>`; });
    }

    function mostrarTransacciones(filtro) {
        const lista = document.getElementById('adminTransactionsList');
        const counts = { verificar: 0, operacion: 0, completado: 0 };
        const filtradas = transaccionesData.filter(t => {
            const estado = (t.estado || '').toLowerCase();
            if (estado === 'verificar') counts.verificar++;
            else if (estado === 'operacion') counts.operacion++;
            if (esCompletadaHoy(t)) counts.completado++;
            return !filtro || estado === filtro.toLowerCase();
        });

        document.getElementById('count-verificar').textContent = counts.verificar;
        document.getElementById('count-operacion').textContent = counts.operacion;
        document.getElementById('count-completado').textContent = counts.completado;

        if (!filtradas.length) {
            lista.innerHTML = `<tr><td colspan="8" style="text-align:center; padding:40px; color:#666;"><i class="fas fa-inbox" style="font-size:1.5em; display:block; margin-bottom:10px;"></i>No hay transacciones en el estado seleccionado.</td></tr>`;
            return;
        }

        let html = '';
        filtradas.forEach(t => {
            const estado = (t.estado || '').toLowerCase();
            let botones = '';
            if (estado === 'verificar') {
                botones = `<button class="btn-action" style="background:#ffc107; color:#343a40;" title="Marcar pago verificado" onclick="window.cambiarEstadoTransaccion(${t.id}, 'operacion')"><i class="fas fa-check-double"></i></button>`;
            } else if (estado === 'operacion') {
                botones = `<button class="btn-action" style="background:#28a745; color:white;" title="Finalizar y liquidar (genera PDF)" onclick="window.liquidarTransaccion(${t.id})"><i class="fas fa-check"></i></button>`;
            } else if (estado === 'completado') {
                botones = `<span style="color:#0c9960;"><i class="fas fa-lock"></i></span>`;
            }
            html += `<tr>
                <td>${t.id}</td>
                <td>${t.fecha || 'N/A'}</td>
                <td><span class="transaction-type ${t.tipo}">${t.tipo}</span></td>
                <td>S/ ${parseFloat(t.monto).toFixed(2)}</td>
                <td title="${t.nombreRemitente || ''}">${t.dniRemitente || 'N/A'}</td>
                <td>${t.nombreDestinatario || 'N/A'}</td>
                <td><span class="status ${estadoClass(estado)}">${t.estado}</span></td>
                <td class="action-cell">
                    ${botones}
                    <button class="btn-action" style="background:var(--azul-oscuro); color:white;" title="Ver Detalles" onclick="window.mostrarDetallesTransaccion('${t.id}')"><i class="fas fa-eye"></i></button>
                </td>
            </tr>`;
        });
        lista.innerHTML = html;
    }

    function cambiarEstadoTransaccion(id, nuevoEstado) {
        Swal.fire({
            title: 'Verificar y poner en Operación',
            text: 'Esto marca el pago como verificado por el Admin. ¿Continuar?',
            icon: 'warning', showCancelButton: true, confirmButtonColor: '#0468BF', cancelButtonColor: '#d33', confirmButtonText: 'Sí, cambiar estado',
        }).then(r => {
            if (!r.isConfirmed) return;
            Swal.fire({ title: 'Procesando...', allowOutsideClick: false, didOpen: () => Swal.showLoading() });
            apiPost('/api/admin/actualizar_estado', { id: id, estado: nuevoEstado })
                .then(response => {
                    Swal.close();
                    if (response.success) { Swal.fire('¡Éxito!', response.message, 'success'); cargarTransacciones(); }
                    else Swal.fire('Error', response.message, 'error');
                })
                .catch(() => { Swal.close(); Swal.fire('Error', 'Error de comunicación.', 'error'); });
        });
    }

    function liquidarTransaccion(id) {
        Swal.fire({
            title: 'Finalizar Operación',
            text: 'Esto genera el comprobante PDF y marca la transacción como COMPLETADA. ¿Confirmas?',
            icon: 'warning', showCancelButton: true, confirmButtonColor: '#0c9960', cancelButtonColor: '#d33', confirmButtonText: 'Sí, liquidar',
        }).then(r => {
            if (!r.isConfirmed) return;
            Swal.fire({ title: 'Liquidando y generando PDF...', allowOutsideClick: false, didOpen: () => Swal.showLoading() });
            apiPost('/api/admin/liquidar', { id: id })
                .then(response => {
                    Swal.close();
                    if (response.success) {
                        Swal.fire({
                            title: '¡Liquidada!',
                            html: `${response.message}<br><a class="btn" style="width:auto; margin-top:10px;" href="${response.comprobanteUrl}" target="_blank"><i class="fas fa-file-pdf"></i> Ver Comprobante</a>`,
                            icon: 'success', confirmButtonColor: '#27368C',
                        });
                        cargarTransacciones();
                    } else Swal.fire('Error', response.message, 'error');
                })
                .catch(() => { Swal.close(); Swal.fire('Error', 'Error de comunicación.', 'error'); });
        });
    }

    function mostrarDetallesTransaccion(id) {
        const t = transaccionesData.find(x => x.id.toString() === id.toString());
        if (!t) return Swal.fire('Error', 'Transacción no encontrada.', 'error');
        const html = `
            <div style="background:#f8f9fa; padding:15px; border-radius:8px; text-align:left;">
                <div class="detail-item"><label>ID:</label><span>#${t.id}</span></div>
                <div class="detail-item"><label>Fecha:</label><span>${t.fecha}</span></div>
                <div class="detail-item"><label>Tipo:</label><span>${t.tipo.toUpperCase()}</span></div>
                <div class="detail-item"><label>Monto:</label><span>S/ ${parseFloat(t.monto).toFixed(2)}</span></div>
                <div class="detail-item"><label>Comisión:</label><span>S/ ${parseFloat(t.comision).toFixed(2)}</span></div>
                <div class="detail-item"><label>Estado:</label><span class="status ${estadoClass(t.estado)}">${t.estado}</span></div>
                <div class="detail-item"><label>Remitente (DNI):</label><span>${t.dniRemitente}</span></div>
                <div class="detail-item"><label>Nombre Remitente:</label><span>${t.nombreRemitente}</span></div>
                ${t.tipo === 'giro'
                    ? `<div class="detail-item"><label>DNI Destinatario:</label><span>${t.dniDestinatario}</span></div>`
                    : `<div class="detail-item"><label>Banco:</label><span>${obtenerNombreBanco(t.bancoDestino)}</span></div>
                       <div class="detail-item"><label>Cuenta:</label><span>${t.cuentaDestino}</span></div>`}
                <div class="detail-item"><label>Nombre Destinatario:</label><span>${t.nombreDestinatario}</span></div>
                <div class="detail-item"><label>Concepto:</label><span>${t.concepto || '-'}</span></div>
                ${t.comprobanteUrl ? `<div style="margin-top:12px; text-align:center;"><a class="btn" style="width:auto;" href="${t.comprobanteUrl}" target="_blank"><i class="fas fa-file-pdf"></i> Ver Comprobante</a></div>` : ''}
            </div>`;
        Swal.fire({ title: `Detalles - Transacción #${id}`, html: html, confirmButtonText: 'Cerrar', confirmButtonColor: '#27368C', width: '600px' });
    }

    window.cargarTransacciones = cargarTransacciones;
    window.cambiarEstadoTransaccion = cambiarEstadoTransaccion;
    window.liquidarTransaccion = liquidarTransaccion;
    window.mostrarDetallesTransaccion = mostrarDetallesTransaccion;

    document.getElementById('filter-estado').addEventListener('change', function () { mostrarTransacciones(this.value); });
    cargarTransacciones();
}

// =====================================================================
// PÁGINA: DASHBOARD SIG (la lógica vive en dashboard.js)
// =====================================================================
function initDashboardPage() {
    const session = getSession();
    if (!session.success || session.role !== 'admin') {
        appState.currentPage = null;
        return navigateTo('index-content');
    }
    if (typeof window.initDashboardSIG === 'function') window.initDashboardSIG();
}

// Exponer navegación global (para onclick / botones inline)
window.navigateTo = navigateTo;
window.logoutUser = logoutUser;
