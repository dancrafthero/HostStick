/* ============================================================
   HostStick
   Main frontend application
   ============================================================ */

"use strict";


/* ============================================================
   STATE
   ============================================================ */

const state = {
    servers: [],
    system: null,
    versions: [],
    versionsLoaded: false,
    versionSoftware: "vanilla",
    versionsRequestId: 0,
    createVersionRequestId: 0,

    games: null,
    gamesPromise: null,

    currentServer: null,
    currentServerTab: "overview",
    modsSupport: {},
    modsSupportRequests: new Set(),

    consoleTimer: null,
    refreshTimer: null,

    actionLocks: new Set(),

    loadingVersions: false
};


/* ============================================================
   DOM HELPERS
   ============================================================ */

function $(id) {
    return document.getElementById(id);
}


function escapeHtml(value) {

    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}


function numberValue(value, fallback = 0) {

    const number = Number(value);

    if (!Number.isFinite(number)) {
        return fallback;
    }

    return number;
}


function clamp(value, min, max) {

    return Math.min(
        max,
        Math.max(
            min,
            value
        )
    );
}


function formatBytes(bytes) {

    const value = numberValue(bytes);

    if (value < 1024) {
        return `${value} B`;
    }

    if (value < 1024 ** 2) {
        return `${(value / 1024).toFixed(1)} KB`;
    }

    if (value < 1024 ** 3) {
        return `${(value / 1024 ** 2).toFixed(1)} MB`;
    }

    if (value < 1024 ** 4) {
        return `${(value / 1024 ** 3).toFixed(1)} GB`;
    }

    return `${(value / 1024 ** 4).toFixed(1)} TB`;
}


function formatPercent(value) {

    const number = clamp(
        numberValue(value),
        0,
        100
    );

    return `${number.toFixed(1)}%`;
}


function formatUptime(seconds) {

    let value = Math.max(
        0,
        Math.floor(
            numberValue(seconds)
        )
    );

    const days = Math.floor(
        value / 86400
    );

    value %= 86400;

    const hours = Math.floor(
        value / 3600
    );

    value %= 3600;

    const minutes = Math.floor(
        value / 60
    );

    const secs = value % 60;

    const parts = [];

    if (days) {
        parts.push(`${days}d`);
    }

    if (hours || days) {
        parts.push(`${hours}h`);
    }

    if (minutes || hours || days) {
        parts.push(`${minutes}m`);
    }

    parts.push(`${secs}s`);

    return parts.join(" ");
}


function formatMemory(value) {

    if (value === null || value === undefined) {
        return "—";
    }

    return String(value);
}


function formatState(stateValue) {

    return String(
        stateValue || "UNKNOWN"
    ).toUpperCase();
}


function serverIsRunning(server) {

    return (
        server &&
        String(server.state).toUpperCase()
        === "RUNNING"
    );
}


function stateClass(value) {

    return String(
        value || "unknown"
    )
        .toLowerCase()
        .replace(/[^a-z0-9_-]/g, "");
}


/* ============================================================
   AUTH (hook)
   ============================================================ */

// This build serves the panel on localhost and the LAN with no account
// stack, so requests need no credentials. Phase 3 reintroduces access
// control (relay / per-box tunnel identity) here.

function isRemotePanel() {
    return !!window.__SBX_REMOTE__;
}

function remoteToken() {
    try { return sessionStorage.getItem("sbx_remote_token") || ""; } catch (error) { return ""; }
}

function setRemoteToken(token) {
    try {
        if (token) { sessionStorage.setItem("sbx_remote_token", token); }
        else { sessionStorage.removeItem("sbx_remote_token"); }
    } catch (error) { /* ignore */ }
}

function authHeaders() {
    const headers = {};
    const token = remoteToken();
    if (token) { headers["X-HostStick-Token"] = token; }
    return headers;
}


function requireSession(response) {

    if (response.status === 401 || response.status === 403) {
        if (isRemotePanel()) {
            showRemoteLogin("Please sign in to continue.");
        }
        throw new Error("Access denied. Sign in again.");
    }
}


function showRemoteLogin(message) {
    document.body.innerHTML =
        '<div class="remote-login"><div class="remote-login-card">' +
        '<h1>HostStick</h1><p class="sub">REMOTE ADMIN</p>' +
        '<p>This panel is being reached over the internet through your relay. ' +
        'Enter the admin password to continue.</p>' +
        '<input id="remote-pw" type="password" data-pw-toggle="1" autocomplete="current-password" placeholder="Admin password">' +
        '<button id="remote-login-btn" type="button">Unlock panel</button>' +
        '<div class="remote-login-msg" id="remote-login-msg">' + escapeHtml(message || "") + '</div>' +
        '</div></div>';

    const input = document.getElementById("remote-pw");
    const btn = document.getElementById("remote-login-btn");
    const msg = document.getElementById("remote-login-msg");

    async function submit() {
        const password = input.value || "";
        if (!password) { msg.textContent = "Enter the password."; return; }
        btn.disabled = true;
        msg.textContent = "Checking\u2026";
        try {
            const response = await fetch("/api/remote/login", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ password: password })
            });
            let data = {};
            try { data = await response.json(); } catch (error) { /* ignore */ }
            if (response.ok && data.success && data.token) {
                setRemoteToken(data.token);
                window.location.reload();
            } else {
                msg.textContent = data.error || "Incorrect password.";
                btn.disabled = false;
            }
        } catch (error) {
            msg.textContent = "Could not reach the panel.";
            btn.disabled = false;
        }
    }

    btn.addEventListener("click", submit);
    input.addEventListener("keydown", function (event) {
        if (event.key === "Enter") { submit(); }
    });
    input.focus();
}


/* ============================================================
   API
   ============================================================ */

async function apiGet(
    path
) {

    const response = await fetch(
        path,
        {
            method: "GET",
            cache: "no-store",
            headers: {
                "Accept": "application/json",
                ...authHeaders()
            }
        }
    );

    let data;

    try {
        data = await response.json();
    } catch {
        data = {};
    }

    requireSession(response);

    if (!response.ok) {

        throw new Error(
            data.error
            || `Request failed (${response.status})`
        );
    }

    return data;
}


async function apiPost(
    path,
    body = {}
) {

    const response = await fetch(
        path,
        {
            method: "POST",
            cache: "no-store",

            headers: {
                "Content-Type": "application/json",
                "Accept": "application/json",
                ...authHeaders()
            },

            body: JSON.stringify(body)
        }
    );

    let data;

    try {
        data = await response.json();
    } catch {
        data = {};
    }

    requireSession(response);

    if (!response.ok) {

        throw new Error(
            data.error
            || `Request failed (${response.status})`
        );
    }

    return data;
}


/* ============================================================
   TOASTS
   ============================================================ */

function toast(
    title,
    message,
    type = "success"
) {

    const container = $("toast-container");

    if (!container) {
        return;
    }

    const element = document.createElement(
        "div"
    );

    element.className =
        `toast ${type}`;

    element.innerHTML = `
        <div class="toast-icon">
            ${type === "error" || type === "warning" ? "!" : "✓"}
        </div>

        <div class="toast-text">

            <div class="toast-title">
                ${escapeHtml(title)}
            </div>

            <div class="toast-message">
                ${escapeHtml(message)}
            </div>

        </div>
    `;

    container.appendChild(
        element
    );

    window.setTimeout(
        () => {
            element.style.opacity = "0";
            element.style.transform = "translateY(8px)";

            window.setTimeout(
                () => element.remove(),
                180
            );
        },
        4200
    );
}


/* ============================================================
   ROUTING
   ============================================================ */

function normalisePath(
    path
) {

    if (!path) {
        return "/";
    }

    if (
        path.length > 1
        && path.endsWith("/")
    ) {
        return path.slice(
            0,
            -1
        );
    }

    return path;
}


function parseRoute() {

    const path = normalisePath(
        window.location.pathname
    );

    if (path === "/") {

        return {
            page: "/",
            server: null
        };
    }

    if (path === "/servers") {

        return {
            page: "/servers",
            server: null
        };
    }

    if (
        path.startsWith(
            "/servers/"
        )
    ) {

        const encodedName =
            path.slice(
                "/servers/".length
            );

        if (!encodedName) {

            return {
                page: "/servers",
                server: null
            };
        }

        return {
            page: "/servers",
            server: decodeURIComponent(
                encodedName
            )
        };
    }

    if (
        [
            "/minecraft",
            "/backups",
            "/network",
            "/plans",
            "/resources",
            "/schedule"
        ].includes(path)
    ) {

        return {
            page: path,
            server: null
        };
    }

    return {
        page: "/",
        server: null
    };
}


function navigate(
    path,
    replace = false
) {

    const target =
        normalisePath(path);

    if (
        window.location.pathname
        !== target
    ) {

        if (replace) {

            window.history.replaceState(
                {},
                "",
                target
            );

        } else {

            window.history.pushState(
                {},
                "",
                target
            );
        }
    }

    renderRoute();
}


function renderRoute() {

    const route =
        parseRoute();

    const pages =
        document.querySelectorAll(
            ".page"
        );

    pages.forEach(
        page => page.classList.remove(
            "active"
        )
    );

    let pageElement;

    if (
        route.server !== null
        && route.page === "/servers"
    ) {

        pageElement =
            $("page-server-detail");

    } else {

        const pageId =
            route.page === "/"
                ? "page-dashboard"
                : `page-${route.page.slice(1)}`;

        pageElement =
            $(pageId);
    }

    if (!pageElement) {

        pageElement =
            $("page-dashboard");

        window.history.replaceState(
            {},
            "",
            "/"
        );
    }

    pageElement.classList.add(
        "active"
    );

    updateNavigation(
        route
    );

    updatePageHeading(
        route
    );

    if (
        route.server !== null
    ) {

        openServerView(
            route.server
        );

    } else {

        stopConsolePolling();

        if (route.page === "/") {
            renderDashboard();
        }

        if (route.page === "/servers") {
            renderServersPage();
        }

        if (route.page === "/minecraft") {
            loadVersions();
        }

        if (route.page === "/network") {
            renderRelay();
        }

        if (route.page === "/plans") {
            renderBillingPage();
        }

        if (route.page === "/resources") {
            renderResources();
        }

        if (route.page === "/backups") {
            renderBackupsPage();
        }
    }

    document.body.classList.remove(
        "sidebar-open"
    );
}


function updateNavigation(
    route
) {

    document.querySelectorAll(
        ".nav-item"
    ).forEach(
        item => {

            const itemRoute =
                item.dataset.route;

            const active =
                route.page === itemRoute;

            item.classList.toggle(
                "active",
                active
            );
        }
    );
}


function updatePageHeading(
    route
) {

    const titles = {
        "/": "Dashboard",
        "/servers": "Servers",
        "/minecraft": "Versions",
        "/backups": "Backups",
        "/network": "Relay",
        "/plans": "Plans",
        "/resources": "Resources",
        "/schedule": "Schedule"
    };

    let title =
        titles[route.page]
        || "Dashboard";

    if (
        route.server !== null
    ) {

        title =
            route.server;
    }

    $("page-title").textContent =
        title;

    const breadcrumbParts = [
        "HostStick"
    ];

    if (
        route.server !== null
    ) {

        breadcrumbParts.push(
            "SERVERS",
            route.server.toUpperCase()
        );

    } else if (
        route.page !== "/"
    ) {

        breadcrumbParts.push(
            route.page
                .slice(1)
                .toUpperCase()
        );

    } else {

        breadcrumbParts.push(
            "DASHBOARD"
        );
    }

    $("breadcrumb").textContent =
        breadcrumbParts.join(
            " / "
        );
}


/* Browser Back / Forward */

window.addEventListener(
    "popstate",
    () => {
        renderRoute();
    }
);


/* ============================================================
   SYSTEM
   ============================================================ */

async function loadSystem() {

    try {

        state.system =
            normaliseSystem(
                await apiGet(
                    "/api/system"
                )
            );

        try {
            state.relay = await apiGet("/api/relay");
        } catch (relayError) {
            state.relay = null;
        }

        renderSystem();
        renderResources();

        // Rebuild the Relay page once when system data first arrives, and
        // on navigation — but NOT on every refresh.
        if (state.system && !state.networkPopulated) {
            state.networkPopulated = true;
            if (parseRoute().page === "/network") {
                renderRelay();
            }
        }

    } catch (error) {

        console.error(
            "System loading failed:",
            error
        );

        toast(
            "System monitor",
            error.message,
            "error"
        );
    }
}


function renderSystem() {

    const info =
        state.system;

    if (!info) {
        return;
    }

    const cpu =
        numberValue(
            info.cpu_usage_percent
        );

    const memory =
        info.memory || {};

    const memoryPercent =
        numberValue(
            memory.percent
        );

    const storage =
        info.storage?.hoststick
        || info.disk
        || {};

    const storagePercent =
        numberValue(
            storage.percent
        );

    const uptime =
        info.uptime || {};

    const cpuInfo =
        info.cpu || {};

    $("dashboard-cpu").textContent =
        formatPercent(cpu);

    $("dashboard-cpu-detail").textContent =
        `${cpuInfo.processor || cpuInfo.architecture || "Processor"} • ${cpuInfo.cpu_count || "?"} logical cores`;

    $("dashboard-cpu-bar").style.width =
        `${clamp(cpu, 0, 100)}%`;

    $("dashboard-memory").textContent =
        formatPercent(memoryPercent);

    $("dashboard-memory-detail").textContent =
        `${formatBytes(memory.used)} / ${formatBytes(memory.total)}`;

    $("dashboard-memory-bar").style.width =
        `${clamp(memoryPercent, 0, 100)}%`;

    $("dashboard-storage").textContent =
        formatPercent(storagePercent);

    $("dashboard-storage-detail").textContent =
        `${formatBytes(storage.used)} / ${formatBytes(storage.total)}`;

    $("dashboard-storage-bar").style.width =
        `${clamp(storagePercent, 0, 100)}%`;

    $("dashboard-uptime").textContent =
        uptime.formatted
        || formatUptime(
            uptime.seconds
        );

    $("dashboard-hostname").textContent =
        info.hostname
        || info.network?.hostname
        || "Unknown host";

    $("system-updated").textContent =
        `Updated ${new Date().toLocaleTimeString()}`;

    updateConnectionAddress(info);
}


// The sidebar shows where the panel is reachable. Prefer the relay's public
// address when connected (a relay IPv4 now, or the official word-based address
// later); fall back to the LAN identity. The relay's own port is used, so a
// relay that publishes the panel on a different port is reflected too.
function updateConnectionAddress(info) {
    state.systemInfo = info || state.systemInfo || {};
    info = state.systemInfo;

    const el = $("connection-address");
    if (!el) { return; }

    const r = state.relay;

    if (r && r.connected) {
        const panelTunnel = (r.tunnels || []).find(
            tunnel => tunnel.name === "panel"
        );
        const port = (panelTunnel && panelTunnel.public_port) || 64001;
        const host = r.public_name || r.public_host;
        if (host) {
            el.textContent = `${host} • Panel :${port}`;
            return;
        }
    }

    const addresses =
        info.addresses
        || (info.network && info.network.addresses)
        || [];

    if (addresses.length) {
        el.textContent = `${addresses[0]} • Panel :64001`;
    }
}


/* ============================================================
   SERVERS
   ============================================================ */

async function loadServers() {

    try {

        const result =
            await apiGet(
                "/api/servers"
            );

        state.servers =
            Array.isArray(result)
                ? result
                : [];

        renderDashboard();
        renderServersPage();

        const route =
            parseRoute();

        if (
            route.server !== null
        ) {
            const detailAlreadyShowing =
                state.detailRendered
                && state.detailRendered.name === route.server
                && state.detailRendered.tab === state.currentServerTab;

            // Avoid rebuilding the open server page during
            // the five-second background refresh. This keeps
            // the console element and its scroll position intact.
            if (!detailAlreadyShowing) {
                renderServerDetail(
                    route.server
                );
            }
        }

    } catch (error) {

        console.error(
            "Server loading failed:",
            error
        );

        $("dashboard-servers").innerHTML =
            emptyStateHtml(
                "Server information unavailable",
                error.message
            );

        $("servers-list").innerHTML =
            emptyStateHtml(
                "Unable to load servers",
                error.message
            );
    }
}


function renderDashboard() {

    const container =
        $("dashboard-servers");

    if (!container) {
        return;
    }

    const active =
        state.servers.filter(
            serverIsRunning
        );

    if (!active.length) {

        container.innerHTML =
            emptyStateHtml(
                "No active servers",
                "Start a server to see it appear here."
            );

        return;
    }

    container.innerHTML =
        active
            .map(
                serverCard
            )
            .join("");
}


function renderServersPage() {

    const container =
        $("servers-list");

    if (!container) {
        return;
    }

    const total =
        state.servers.length;

    const running =
        state.servers.filter(
            serverIsRunning
        ).length;

    const stopped =
        state.servers.filter(
            server =>
                ![
                    "RUNNING",
                    "STARTING",
                    "STOPPING",
                    "CRASHED",
                    "ERROR"
                ].includes(
                    String(
                        server.state
                    ).toUpperCase()
                )
        ).length;

    const attention =
        state.servers.filter(
            server =>
                [
                    "CRASHED",
                    "ERROR"
                ].includes(
                    String(
                        server.state
                    ).toUpperCase()
                )
        ).length;

    $("server-summary-total").textContent =
        total;

    $("server-summary-running").textContent =
        running;

    $("server-summary-stopped").textContent =
        stopped;

    $("server-summary-error").textContent =
        attention;

    if (!state.servers.length) {

        const emptyHtml = getStartedHtml();
        if (container.__sbRendered !== emptyHtml) {
            container.innerHTML = emptyHtml;
            container.__sbRendered = emptyHtml;
        }

        return;
    }

    const query = (
        (($("server-search") || {}).value || "")
    ).trim().toLowerCase();

    const shown = query
        ? state.servers.filter(function (server) {
            return String(server.name || "").toLowerCase().includes(query);
        })
        : state.servers;

    const listHtml = shown.length
        ? shown.map(serverCard).join("")
        : emptyStateHtml(
            "No servers match",
            "No server name contains \u201c" + query + "\u201d."
        );

    // The list is re-rendered on every poll; replacing innerHTML rebuilds the
    // icon <img>, which re-fetches the image and flashes (very visible on
    // mobile). Only touch the DOM when the markup actually changed.
    if (container.__sbRendered !== listHtml) {
        container.innerHTML = listHtml;
        container.__sbRendered = listHtml;
    }
}


document.addEventListener("input", function (event) {
    if (event.target.closest("#server-search")) {
        renderServersPage();
    }
});


document.addEventListener("click", function (event) {
    const button = event.target.closest("[data-seed-toggle]");
    if (!button) { return; }
    const input = button.parentNode && button.parentNode.querySelector("input");
    if (!input) { return; }
    const revealing = input.type === "password";
    input.type = revealing ? "text" : "password";
    button.textContent = revealing ? "Hide" : "Show";
});


// Modal backdrops should only close when the press AND the release both land
// on the backdrop itself. Dragging from inside a dialog out to the edge (to
// select text, say) used to fire a backdrop click and close it, losing your
// input — this swallows that stray click.
let modalPressStartOnBackdrop = false;
document.addEventListener("mousedown", function (event) {
    const target = event.target;
    modalPressStartOnBackdrop = !!(
        target && target.classList && target.classList.contains("modal-backdrop")
    );
}, true);
document.addEventListener("click", function (event) {
    const target = event.target;
    if (!target || !target.classList || !target.classList.contains("modal-backdrop")) {
        return;
    }
    if (!modalPressStartOnBackdrop) {
        event.stopPropagation();
        event.preventDefault();
    }
}, true);


function serverCard(
    server
) {

    const running =
        serverIsRunning(
            server
        );

    const stateValue =
        formatState(
            server.state
        );

    const type =
        server.type
        || server.server_type
        || "generic";

    const version =
        server.version
        || "No version configured";

    const address = relayAddressFor(server.name) || localLanAddress(server);

    const hasIcon = !!server.has_icon;

    const attention =
        ["CRASHED", "ERROR"].includes(
            String(server.state).toUpperCase()
        );

    let actions = `
        <a
            class="open-action"
            href="/servers/${encodeURIComponent(server.name)}"
        >
            Open
        </a>

        <button
            class="secondary-button"
            type="button"
            data-rename-server="${escapeHtml(server.name)}"
        >
            ✎ Rename
        </button>
    `;

    if (running) {

        actions += `
            <button
                class="secondary-button"
                type="button"
                data-action="restart"
                data-server="${escapeHtml(server.name)}"
            >
                Restart
            </button>

            <button
                class="stop-action"
                type="button"
                data-action="stop"
                data-server="${escapeHtml(server.name)}"
            >
                Stop
            </button>
        `;

    } else {

        actions += `
            <button
                class="start-action"
                type="button"
                data-action="start"
                data-server="${escapeHtml(server.name)}"
            >
                Start
            </button>
        `;
    }

    const stateModifier =
        stateClass(
            server.state
        );

    return `
        <article
            class="server-card ${running ? "running" : ""} ${attention ? "attention" : ""}"
        >

            <div class="server-card-header">

                <div class="server-card-icon${hasIcon ? "" : " no-icon"}">
                    ${hasIcon ? '<img src="/api/servers/' + encodeURIComponent(server.name) + '/icon" alt="" width="46" height="46">' : ""}
                    <img class="server-card-icon-fallback" src="/logo-grey.svg" alt="" width="34" height="34">
                </div>

                <div class="server-title">

                    <h3>
                        ${escapeHtml(server.name)}
                    </h3>

                    <div class="server-subtitle">
                        <span>
                            ${escapeHtml(type)}
                        </span>

                        <span>•</span>

                        <span>
                            ${escapeHtml(version)}
                        </span>
                    </div>

                </div>

                <div
                    class="server-state ${stateModifier}"
                >
                    <span
                        class="status-dot ${
                            running
                                ? ""
                                : stateModifier === "crashed"
                                    ? "danger"
                                    : "offline"
                        }"
                    ></span>

                    ${escapeHtml(stateValue)}
                </div>

            </div>


            <div class="server-address">
                <span>ADDRESS</span>
                <code>${escapeHtml(address)}</code>
            </div>


            <div class="server-actions">
                ${actions}
            </div>

        </article>
    `;
}


function emptyStateHtml(
    title,
    message
) {

    return `
        <div class="empty-state">

            <div class="empty-icon">
                ◌
            </div>

            <h3>
                ${escapeHtml(title)}
            </h3>

            <p>
                ${escapeHtml(message)}
            </p>

        </div>
    `;
}


function getStartedHtml() {

    return `
        <div class="empty-state get-started">

            <div class="empty-icon">
                ◌
            </div>

            <h3>
                Create your first server
            </h3>

            <p class="gs-intro">
                Install a Minecraft <a class="gs-link" href="/minecraft">version</a>,
                create your Minecraft server, then start it. Nothing is
                downloaded without your approval.
            </p>

            <ol class="get-started-steps">
                <li><strong>Install a Minecraft version</strong> — open the
                    <a class="gs-link" href="/minecraft">Versions</a> page and
                    install a software and version number.</li>
                <li><strong>Create the server</strong> — select your version,
                    give it a name, then customise your options.</li>
                <li><strong>Configure your settings</strong> — open your
                    server's configuration panel, and modify it as you need.</li>
                <li><strong>Start it</strong> — your server will run on a port
                    on your device; setup a relay for friends to join outside
                    your wifi network.</li>
            </ol>

            <button
                class="primary-button"
                type="button"
                data-get-started
            >
                + Create Server
            </button>

        </div>
    `;
}


/* ============================================================
   SERVER ACTIONS
   ============================================================ */

async function serverAction(
    name,
    action,
    button = null
) {

    const lockKey =
        `${action}:${name}`;

    if (
        state.actionLocks.has(
            lockKey
        )
    ) {

        return;
    }

    state.actionLocks.add(
        lockKey
    );

    const labels = {
        start: "Starting",
        stop: "Stopping",
        restart: "Restarting"
    };

    setButtonBusy(
        button,
        `${labels[action] || "Working"}\u2026`
    );

    try {

        toast(
            labels[action] || "Working",
            name
        );

        const result = await apiPost(
            `/api/servers/${encodeURIComponent(name)}/${action}`
        );

        recordPortChanges(name, result);

        toast(
            "HostStick",
            `${name} ${action} request completed.`
        );

        await wait(
            action === "start"
                ? 1000
                : 500
        );

        await loadServers();

        const route =
            parseRoute();

        if (
            route.server === name
        ) {

            renderServerDetail(
                name
            );
        }

    } catch (error) {

        toast(
            "Server action failed",
            error.message,
            "error"
        );

        await loadServers();

    } finally {

        state.actionLocks.delete(
            lockKey
        );
    }
}


function wait(
    milliseconds
) {

    return new Promise(
        resolve =>
            window.setTimeout(
                resolve,
                milliseconds
            )
    );
}


/* Event delegation for server cards */

document.addEventListener(
    "click",
    event => {

        const button =
            event.target.closest(
                "[data-action][data-server]"
            );

        if (!button) {
            return;
        }

        event.preventDefault();

        const action =
            button.dataset.action;

        const name =
            button.dataset.server;

        serverAction(
            name,
            action,
            button
        );
    }
);


/* ============================================================
   SERVER DETAIL
   ============================================================ */

function openServerView(
    name
) {

    state.currentServer =
        name;

    renderServerDetail(
        name
    );

    startConsolePolling(
        name
    );
}


function findServer(
    name
) {

    return state.servers.find(
        server =>
            server.name === name
    );
}


function renderServerDetail(
    name
) {

    const container =
        $("server-detail-content");

    if (!container) {
        return;
    }

    const server =
        findServer(
            name
        );

    if (!server) {

        container.innerHTML =
            emptyStateHtml(
                "Server not found",
                `No server named "${name}" exists.`
            );

        return;
    }

    const running =
        serverIsRunning(
            server
        );

    const tabsAllowed =
        tabsForServer(
            server
        );

    const tabVisible = id =>
        !tabsAllowed
        || tabsAllowed.includes(id);

    let activeTab =
        state.currentServerTab;

    if (
        tabsAllowed
        && !tabsAllowed.includes(activeTab)
    ) {

        activeTab = "overview";

        state.currentServerTab = "overview";
    }

    const modsSoftware = String(server.software || "vanilla").toLowerCase();
    const modsSupport = state.modsSupport[name] || null;
    const gameModsEntry = gameEntry(serverTypeOf(server)) || {};
    const gameModsDir = gameModsEntry.mods_dir;
    const gameModLists = gameModsEntry.mod_lists;
    const showModsTab = (isMinecraft(server) && modrinthKind(modsSoftware)
        && modsSupport && (modsSupport.status === "supported" || modsSupport.status === "unavailable"))
        || (!isMinecraft(server) && (!!gameModsDir || !!(gameModLists && gameModLists.length)));

    let actionButtons = "";

    if (running) {

        actionButtons += `
            <button
                class="secondary-button"
                data-detail-action="restart"
            >
                ↻ Restart
            </button>

            <button
                class="danger-button"
                data-detail-action="stop"
            >
                ■ Stop
            </button>
        `;

    } else {

        actionButtons += `
            <button
                class="primary-button"
                data-detail-action="start"
            >
                ▶ Start
            </button>
        `;
    }

    let preservedTab = null;

    const previousRender = state.detailRendered;

    if (
        previousRender
        && previousRender.name === name
        && previousRender.tab === activeTab
        && STATEFUL_DETAIL_TABS.has(activeTab)
    ) {

        const existingTab =
            $("server-detail-tab-content");

        if (existingTab && existingTab.childElementCount) {

            existingTab.remove();

            preservedTab = existingTab;
        }
    }

    const tabDefs = [
        ["overview", "Overview"],
        ["installations", "Installation"],
        ["console", "Console"],
        ["files", "Files"],
        ["configuration", "Configuration"],
        ["backups", "Backups"],
        ["players", "Players"],
        ["logs", "Logs"]
    ];

    let tabsHtml = '<div class="server-tabs">' + tabDefs
        .filter(entry => tabVisible(entry[0]))
        .map(
            entry => '<button class="server-tab '
                + (activeTab === entry[0] ? "active" : "")
                + '" data-server-tab="' + entry[0] + '">'
                + entry[1]
                + '</button>'
        )
        .join("");

    if (showModsTab && tabVisible("mods")) {

        tabsHtml += '<button class="server-tab '
            + (activeTab === "mods" ? "active" : "")
            + '" data-server-tab="mods">' + modsTabLabel(modsSoftware) + '</button>';
    }

    tabsHtml += "</div>";

    container.innerHTML = `

        <div class="server-detail-header">

            <div>

                <a
                    href="/servers"
                    class="back-link"
                >
                    ← Back to Servers
                </a>

                <h2>
                    ${escapeHtml(server.name)}
                </h2>

                <div class="server-detail-type">
                    ${escapeHtml(
                        server.type
                        || server.server_type
                        || "generic"
                    )}
                    ${server.version
                        ? ` • Minecraft ${escapeHtml(server.version)}`
                        : ""
                    }
                </div>

            </div>


            <div class="detail-actions">

                ${actionButtons}

            </div>

        </div>


        ${portNoticeHtml(server.name)}

        ${serverAddressCardHtml(server)}


        ${tabsHtml}


        <div id="server-detail-tab-content">
        </div>
    `;

    state.detailRendered = {
        name,
        tab: activeTab
    };

    if (preservedTab) {

        $("server-detail-tab-content")
            .replaceWith(preservedTab);

        return;
    }

    renderServerTab(
        server,
        activeTab
    );
    checkServerModsSupport(server);
}


function renderServerTab(
    server,
    tab
) {

    const container =
        $("server-detail-tab-content");

    if (!container) {
        return;
    }

    if (tab === "overview") {

        container.innerHTML = `
            <div class="detail-panel">

                <h3>
                    Server Overview
                </h3>

                <p class="detail-panel-description">
                    Core configuration and runtime information.
                </p>

                <div class="info-grid">

                    <div class="info-row">
                        <span>NAME</span>
                        <strong>${escapeHtml(server.name)}</strong>
                    </div>

                    <div class="info-row">
                        <span>VERSION</span>
                        <strong>${escapeHtml(server.version || "Not configured")}</strong>
                    </div>

                    <div class="info-row">
                        <span>GAME PORT</span>
                        <strong>${escapeHtml(server.port)}</strong>
                    </div>

                    <div class="info-row">
                        <span>DIRECTORY</span>
                        <strong>${escapeHtml(server.directory)}</strong>
                    </div>

                    <div class="info-row">
                        <span>MEMORY</span>
                        <strong>${escapeHtml(formatServerMemory(server))}</strong>
                    </div>

                    <div class="info-row">
                        <span>UPTIME</span>
                        <strong>${
                            escapeHtml(
                                serverIsRunning(server)
                                    ? (server.uptime || "\u2014")
                                    : "Not running"
                            )
                        }</strong>
                    </div>

                </div>

                ${installCardHtml(server)}

                ${dangerZoneHtml(server)}

            </div>
        `;

        refreshInstallCard(server.name);

        return;
    }


    if (tab === "console") {

        container.innerHTML = `
            <div class="detail-panel console-wrap">

                <h3>
                    Live Console
                </h3>

                <p class="detail-panel-description">
                    Server output and command input.
                </p>

                <pre
                    id="console-output"
                    class="console-output"
                >Loading console…</pre>

                <form
                    id="console-form"
                    class="console-input"
                >

                    <input
                        id="console-command"
                        type="text"
                        autocomplete="off"
                        placeholder="Enter a server command…"
                    >

                    <button
                        class="primary-button"
                        type="submit"
                    >
                        Send
                    </button>

                </form>

            </div>
        `;

        loadConsole(
            server.name
        );

        return;
    }


    if (tab === "files") {

        renderFilesTab(
            server
        );

        return;
    }


    if (tab === "configuration") {

        container.innerHTML = `
            <div class="detail-panel">

                <h3>
                    Configuration
                </h3>

                <p class="detail-panel-description">
                    Server properties, memory, ports, Java runtime,
                    startup options and version management will be
                    editable here.
                </p>

                <div class="info-grid">

                    <div class="info-row">
                        <span>MEMORY MINIMUM</span>
                        <strong>
                            ${escapeHtml(
                                server.memory_min || "—"
                            )}
                        </strong>
                    </div>

                    <div class="info-row">
                        <span>MEMORY MAXIMUM</span>
                        <strong>
                            ${escapeHtml(
                                server.memory_max || "—"
                            )}
                        </strong>
                    </div>

                    <div class="info-row">
                        <span>GAME PORT</span>
                        <strong>
                            ${escapeHtml(server.port)}
                        </strong>
                    </div>

                    <div class="info-row">
                        <span>MANAGEMENT PORT</span>
                        <strong>
                            ${escapeHtml(
                                server.management_port || "—"
                            )}
                        </strong>
                    </div>

                    <div class="info-row">
                        <span>MINECRAFT VERSION</span>
                        <strong>
                            ${escapeHtml(
                                server.version || "—"
                            )}
                        </strong>
                    </div>

                    <div class="info-row">
                        <span>SERVER DIRECTORY</span>
                        <strong>
                            ${escapeHtml(
                                server.directory
                            )}
                        </strong>
                    </div>

                </div>

            </div>
        `;

        return;
    }


    if (tab === "backups") {

        renderBackupsTab(
            server
        );

        return;
    }


    if (tab === "players") {

        if (!isMinecraft(server)) {

            container.innerHTML =
                '<div class="detail-panel"><div class="players-header"><div>' +
                '<h3>Players</h3>' +
                '<p class="detail-panel-description">Live player lists for ' +
                escapeHtml(typeLabel(serverTypeOf(server))) +
                ' are not available yet.</p></div></div>' +
                '<div class="empty-state"><div class="empty-icon">◉</div>' +
                '<h3>Not available yet</h3>' +
                '<p>This game does not expose a player list to HostStick ' +
                'yet. Use the Configuration tab to change gameplay options ' +
                'and the Files tab to edit the game\u2019s own admin files.</p>' +
                '</div></div>';

            return;
        }

        container.innerHTML = `
            <div class="detail-panel">

                <div class="players-header">

                    <div>
                        <h3>
                            Players
                        </h3>

                        <p class="detail-panel-description">
                            Live player information from the Minecraft
                            management interface.
                        </p>
                    </div>

                    <button
                        class="secondary-button"
                        type="button"
                        data-players-refresh
                    >
                        ↻ Refresh
                    </button>

                </div>

                <div id="server-players">
                    <div class="empty-state">
                        <div class="empty-icon">◉</div>
                        <h3>Checking players…</h3>
                        <p>Contacting the server management API.</p>
                    </div>
                </div>

            </div>
        `;

        loadPlayers(
            server.name
        );

        return;
    }


    if (tab === "logs") {

        container.innerHTML = `
            <div class="detail-panel console-wrap">

                <h3>
                    Server Logs
                </h3>

                <p class="detail-panel-description">
                    Recent output from server.log.
                </p>

                <pre
                    id="logs-output"
                    class="console-output"
                >Loading logs…</pre>

            </div>
        `;

        loadLogs(
            server.name
        );

        return;
    }
}


/* Detail tab clicks */

document.addEventListener(
    "click",
    event => {

        const tab =
            event.target.closest(
                "[data-server-tab]"
            );

        if (tab) {

            state.currentServerTab =
                tab.dataset.serverTab;

            if (
                state.currentServer
            ) {

                renderServerDetail(
                    state.currentServer
                );
            }

            return;
        }


        const action =
            event.target.closest(
                "[data-detail-action]"
            );

        if (action) {

            if (
                !state.currentServer
            ) {
                return;
            }

            serverAction(
                state.currentServer,
                action.dataset.detailAction
            );
        }
    }
);


/* ============================================================
   CONSOLE
   ============================================================ */

async function loadConsole(
    name
) {

    const output =
        $("console-output");

    if (!output) {
        return;
    }

    try {

        const data =
            await apiGet(
                `/api/servers/${encodeURIComponent(name)}/logs?lines=500`
            );

        const lines =
            Array.isArray(data.lines)
                ? data.lines
                : [];

        const previousScrollTop = output.scrollTop;
        const previousScrollHeight = output.scrollHeight;
        const wasAtBottom =
            previousScrollHeight
            - output.scrollTop
            - output.clientHeight <= 40;

        const newText =
            lines.join("\n")
            || "No server log output yet.";

        if (output.textContent !== newText) {
            output.textContent = newText;
        }

        if (wasAtBottom) {
            output.scrollTop = output.scrollHeight;
        } else {
            // Keep the same visible log position while new lines arrive.
            output.scrollTop = previousScrollTop;
        }

    } catch (error) {

        output.textContent =
            `Unable to load console:\n${error.message}`;
    }
}


function startConsolePolling(
    name
) {

    stopConsolePolling();

    state.consoleTimer =
        window.setInterval(
            () => {

                if (
                    state.currentServer
                    !== name
                ) {
                    return;
                }

                if (
                    state.currentServerTab
                    === "console"
                ) {

                    loadConsole(
                        name
                    );
                }

            },
            2000
        );
}


function stopConsolePolling() {

    if (
        state.consoleTimer
    ) {

        window.clearInterval(
            state.consoleTimer
        );

        state.consoleTimer =
            null;
    }
}


document.addEventListener(
    "submit",
    async event => {

        if (
            event.target.id
            !== "console-form"
        ) {
            return;
        }

        event.preventDefault();

        const input =
            $("console-command");

        const command =
            input.value.trim();

        if (!command) {
            return;
        }

        const name =
            state.currentServer;

        if (!name) {
            return;
        }

        input.disabled = true;

        try {

            await apiPost(
                `/api/servers/${encodeURIComponent(name)}/console`,
                {
                    command
                }
            );

            input.value = "";

            await loadConsole(
                name
            );

        } catch (error) {

            toast(
                "Console command failed",
                error.message,
                "error"
            );

        } finally {

            input.disabled = false;
            input.focus();
        }
    }
);


/* ============================================================
   PLAYERS
   ============================================================ */

function extractPlayers(
    data
) {

    if (
        Array.isArray(data)
    ) {
        return data;
    }

    if (
        Array.isArray(
            data?.players
        )
    ) {
        return data.players;
    }

    if (
        Array.isArray(
            data?.result?.players
        )
    ) {
        return data.result.players;
    }

    return [];
}


/* ============================================================
   LOGS
   ============================================================ */

async function loadLogs(
    name
) {

    const output =
        $("logs-output");

    if (!output) {
        return;
    }

    try {

        const data =
            await apiGet(
                `/api/servers/${encodeURIComponent(name)}/logs?lines=1000`
            );

        const distanceFromBottom =
            output.scrollHeight
            - output.scrollTop
            - output.clientHeight;

        const wasAtBottom =
            distanceFromBottom <= 40;

        output.textContent =
            Array.isArray(data.lines)
                ? data.lines.join("\n")
                : "No log output.";

        if (wasAtBottom) {
            output.scrollTop = output.scrollHeight;
        } else {
            output.scrollTop = Math.max(
                0,
                output.scrollHeight
                    - output.clientHeight
                    - distanceFromBottom
            );
        }

    } catch (error) {

        output.textContent =
            `Unable to load logs:\n${error.message}`;
    }
}


/* ============================================================
   MINECRAFT VERSIONS
   ============================================================ */

async function loadVersions(
    forceRefresh = false
) {
    const software =
        $("version-software-filter")?.value || "vanilla";

    const snapshots =
        software === "vanilla"
        && Boolean($("show-snapshots")?.checked);

    const snapshotToggle = $("show-snapshots");
    const snapshotControl =
        snapshotToggle?.closest(".toggle-control");

    if (snapshotControl) {
        snapshotControl.hidden = software !== "vanilla";
    }

    if (
        state.versionsLoaded
        && state.versionSoftware === software
        && !forceRefresh
    ) {
        renderVersions();

        if (
            ($("create-software")?.value || "vanilla")
            === software
        ) {
            populateVersionSelector(state.versions);
        }

        return;
    }

    const requestId = ++state.versionsRequestId;
    state.loadingVersions = true;

    const container = $("minecraft-library");

    if (container) {
        container.innerHTML = emptyStateHtml(
            `Loading ${softwareLabel(software)} versions`,
            "Reading the software version list…"
        );
    }

    try {
        let endpoint;

        if (software === "vanilla") {
            endpoint =
                "/api/minecraft/versions"
                + (snapshots ? "?snapshots=true" : "");
        } else {
            endpoint =
                "/api/minecraft/software/versions"
                + `?software=${encodeURIComponent(software)}`;
        }

        const result = await apiGet(endpoint);

        // Ignore results from an older selection if the user
        // switched software while the request was in flight.
        if (requestId !== state.versionsRequestId) {
            return;
        }

        state.versions = Array.isArray(result) ? result : [];
        state.versionSoftware = software;
        state.versionsLoaded = true;

        renderVersions();

        if (
            ($("create-software")?.value || "vanilla")
            === software
        ) {
            populateVersionSelector(state.versions);
        }
    } catch (error) {
        if (requestId !== state.versionsRequestId) {
            return;
        }

        if (container) {
            container.innerHTML = emptyStateHtml(
                `${softwareLabel(software)} library unavailable`,
                error.message
            );
        }

        toast(
            `${softwareLabel(software)} library`,
            error.message,
            "error"
        );
    } finally {
        if (requestId === state.versionsRequestId) {
            state.loadingVersions = false;
        }
    }
}


function softwareLabel(software) {
    const labels = {
        vanilla: "Vanilla",
        paper: "Paper",
        fabric: "Fabric",
        spigot: "Spigot",
        bukkit: "Bukkit",
        forge: "Forge",
        neoforge: "NeoForge",
        sponge: "Sponge"
    };

    return labels[software] || software;
}


function modrinthKind(software) {
    const map = {
        fabric: "mod",
        forge: "mod",
        neoforge: "mod",
        paper: "plugin",
        spigot: "plugin",
        bukkit: "plugin",
        sponge: "plugin"
    };
    return map[String(software || "").toLowerCase()] || null;
}


function modsTabLabel(software) {
    return modrinthKind(software) === "plugin" ? "Plugins" : "Mods";
}


function renderVersions() {

    const container =
        $("minecraft-library");

    if (!container) {
        return;
    }

    const search =
        (
            $("version-search")?.value
            || ""
        )
            .trim()
            .toLowerCase();

    const showSnapshots =
        $("show-snapshots")?.checked
        || false;

    let versions =
        state.versions.filter(
            version => {

                const id =
                    String(
                        version.id
                        || version.version
                        || ""
                    );

                const type =
                    String(
                        version.type
                        || "release"
                    ).toLowerCase();

                if (
                    state.versionSoftware === "vanilla"
                    && !showSnapshots
                    && type !== "release"
                ) {
                    return false;
                }

                if (
                    search
                    && !id.toLowerCase().includes(
                        search
                    )
                ) {
                    return false;
                }

                return true;
            }
        );

    if (!versions.length) {

        container.innerHTML =
            emptyStateHtml(
                "No versions found",
                "Try a different search or enable snapshots."
            );

        return;
    }

    container.innerHTML =
        versions
            .map(
                versionCard
            )
            .join("");
}


function versionCard(
    version
) {
    const id = String(
        version.id || version.version || ""
    );

    const type = String(version.type || "release");
    const software = state.versionSoftware || "vanilla";
    const label = softwareLabel(software);

    const installed = Boolean(
        version.installed || version.is_installed
    );

    const snapshot =
        software === "vanilla"
        && type.toLowerCase() !== "release";

    let button = "";

    if (installed) {
        button = `
            <div class="version-actions">
                <button
                    class="secondary-button"
                    type="button"
                    disabled
                >
                    Installed
                </button>
                <button
                    class="danger-button"
                    type="button"
                    data-remove-version="${escapeHtml(id)}"
                    data-remove-software="${escapeHtml(software)}"
                    title="Remove this installed version"
                >
                    Remove
                </button>
            </div>
        `;
    } else {
        button = `
            <button
                class="primary-button"
                type="button"
                data-install-version="${escapeHtml(id)}"
                data-install-software="${escapeHtml(software)}"
            >
                Install
            </button>
        `;
    }

    return `
        <article class="version-card">
            <div class="version-info">
                <div class="version-name">
                    ${escapeHtml(id)}
                </div>

                <div class="version-type">
                    ${escapeHtml(label)} · ${escapeHtml(type)}
                </div>

                ${installed
                        ? `
                            <div class="version-installed">
                                ● INSTALLED
                            </div>
                        `
                        : snapshot
                            ? `
                                <div class="version-installed version-snapshot">
                                    SNAPSHOT
                                </div>
                            `
                            : ""}
            </div>

            ${button}
        </article>
    `;
}


document.addEventListener(
    "click",
    event => {
        const installButton = event.target.closest(
            "[data-install-version]"
        );

        if (installButton) {
            installMinecraftVersion(
                installButton.dataset.installVersion,
                installButton.dataset.installSoftware || "vanilla",
                installButton
            );
            return;
        }

        const removeButton = event.target.closest(
            "[data-remove-version]"
        );

        if (removeButton) {
            removeMinecraftVersion(
                removeButton.dataset.removeVersion,
                removeButton.dataset.removeSoftware || "vanilla"
            );
            return;
        }
    }
);


function setButtonBusy(button, label) {
    if (!button || !button.classList) { return; }

    if (!button.dataset.busyLabel) {
        button.dataset.busyLabel = button.textContent.trim();
    }

    button.classList.add("is-busy");
    button.disabled = true;
    button.textContent = label;
}

function clearButtonBusy(button) {
    if (!button || !button.classList) { return; }

    button.classList.remove("is-busy");

    if (button.dataset && button.dataset.busyLabel) {
        button.textContent = button.dataset.busyLabel;
        delete button.dataset.busyLabel;
    }
}


function setInstallStatus(text, error, jobId, progress) {
    const id = jobId ? "install-status-" + jobId : "install-status";
    let element = $(id);

    if (!text) {
        if (element) { element.remove(); }
        return;
    }

    if (!element) {
        element = document.createElement("div");
        element.id = id;
        element.className = "install-status";
        if (jobId) {
            element.dataset.jobId = jobId;
        }
        element.innerHTML =
            '<div class="install-status-label"></div>' +
            '<div class="install-progress">' +
            '<div class="install-progress-fill"></div>' +
            '</div>';
        // Float the progress at the bottom of the screen so it is visible
        // even while the user scrolls through the long version list.
        let stack = $("install-status-stack");

        if (!stack) {

            stack = document.createElement("div");
            stack.id = "install-status-stack";
            stack.className = "install-status-stack";

            document.body.appendChild(stack);
        }

        stack.appendChild(element);
    }

    const label = element.querySelector(".install-status-label");
    const bar = element.querySelector(".install-progress");
    const fill = element.querySelector(".install-progress-fill");

    if (label) { label.textContent = text; }

    const hasProgress = typeof progress === "number" && progress > 0;
    if (bar) { bar.style.display = hasProgress ? "" : "none"; }
    if (fill && hasProgress) {
        fill.style.width = Math.max(2, Math.min(100, progress)) + "%";
    }

    element.classList.toggle("error", Boolean(error));
}

function clearInstallStatus(jobId) {
    const id = jobId ? "install-status-" + jobId : "install-status";
    const element = $(id);
    if (element) { element.remove(); }

    const stack = $("install-status-stack");
    if (stack && !stack.children.length) { stack.remove(); }
}


async function pollSoftwareInstall(job, software, version) {
    const started = Date.now();
    const label = softwareLabel(software);

    for (;;) {
        await new Promise(resolve => setTimeout(resolve, 2000));

        let data;
        try {
            data = await apiGet(
                `/api/minecraft/software/install/status?job=${encodeURIComponent(job)}`
            );
        } catch (error) {
            clearInstallStatus(job);
            throw error;
        }

        if (data.status === "done") {
            clearInstallStatus(job);
            return data;
        }

        if (data.status === "error") {
            clearInstallStatus(job);
            throw new Error(data.message || "Install failed.");
        }

        // Use real progress if available, otherwise fallback to elapsed time
        if (typeof data.progress === "number" && data.progress > 0) {
            const msg = data.progress_message || `${data.progress}%`;
            setInstallStatus(`${label} ${version}: ${msg}`, false, job, data.progress);
        } else {
            const seconds = Math.round((Date.now() - started) / 1000);
            setInstallStatus(`${label} ${version}: installing… ${seconds}s`, false, job, 0);
        }
    }
}


async function installMinecraftVersion(
    version,
    software = "vanilla",
    button = null
) {
    const lockKey = `install:${software}:${version}`;

    if (state.actionLocks.has(lockKey)) {
        return;
    }

    state.actionLocks.add(lockKey);

    setButtonBusy(button, "Installing\u2026");

    try {
        const started = await apiPost(
            "/api/minecraft/software/install",
            { software, version }
        );

        if (!started || !started.job) {
            throw new Error("The install job could not be started.");
        }

        setInstallStatus(`${softwareLabel(software)} ${version}: installing…`, false, started.job, 0);
        await pollSoftwareInstall(started.job, software, version);

        toast(
            `${softwareLabel(software)} installed`,
            `${softwareLabel(software)} ${version} is ready.`
        );

        state.versionsLoaded = false;

        // Refresh the visible library. The create form's
        // options are fetched separately for its own software.
        await loadVersions(true);

        if (
            ($("create-software")?.value || "vanilla")
            === software
        ) {
            await loadCreateVersionOptions();
        }
    } catch (error) {
        setInstallStatus("");
        clearButtonBusy(button);
        toast(
            `${softwareLabel(software)} installation failed`,
            error.message,
            "error"
        );
    } finally {
        clearButtonBusy(button);
        state.actionLocks.delete(lockKey);
    }
}


async function refreshMinecraftVersions() {

    const software =
        $("version-software-filter")?.value || "vanilla";

    try {

        if (software === "vanilla") {
            toast(
                "Versions",
                "Refreshing Mojang version manifest…"
            );

            await apiPost(
                "/api/minecraft/versions/refresh"
            );
        } else {
            toast(
                softwareLabel(software),
                `Reloading ${softwareLabel(software)} versions…`
            );
        }

        state.versionsLoaded =
            false;

        await loadVersions(
            true
        );

        toast(
            "Versions",
            "Version library refreshed."
        );

    } catch (error) {

        toast(
            "Version refresh failed",
            error.message,
            "error"
        );
    }
}


async function removeMinecraftVersion(
    version,
    software = "vanilla"
) {
    const lockKey = `remove:${software}:${version}`;

    if (state.actionLocks.has(lockKey)) {
        return;
    }

    state.actionLocks.add(lockKey);

    try {
        const confirmed = await openDialog({
            eyebrow: "REMOVE VERSION",
            title: `Remove ${softwareLabel(software)} ${version}?`,
            danger: true,
            confirmLabel: "Remove",
            busyLabel: "Removing…",
            confirmText: version,
            message: `
                <p>
                    This will permanently delete
                    <strong>${escapeHtml(softwareLabel(software))} ${escapeHtml(version)}</strong>
                    and its installation files.
                </p>
                <p>
                    Any servers using this version will need to be updated
                    or recreated with a different version.
                </p>
            `,
            submit: async () => {
                await apiPost(
                    "/api/minecraft/software/remove",
                    { software, version }
                );
            }
        });

        if (!confirmed) {
            return;
        }

        toast(
            `${softwareLabel(software)} removed`,
            `${softwareLabel(software)} ${version} has been removed.`
        );

        state.versionsLoaded = false;
        await loadVersions(true);

        if (
            ($("create-software")?.value || "vanilla")
            === software
        ) {
            await loadCreateVersionOptions();
        }
    } catch (error) {
        toast(
            `${softwareLabel(software)} removal failed`,
            error.message,
            "error"
        );
    } finally {
        state.actionLocks.delete(lockKey);
    }
}


function populateVersionSelector(
    versions = state.versions
) {
    const select = $("create-version");

    if (!select) {
        return;
    }

    const current = select.value;

    const installedVersions = versions.filter(
        version => Boolean(
            version.installed || version.is_installed
        )
    );

    if (!installedVersions.length) {
        select.innerHTML = `
            <option value="">
                No installed versions for this software
            </option>
        `;
        return;
    }

    select.innerHTML = installedVersions
        .map(version => {
            const id = version.id || version.version;

            return `
                <option value="${escapeHtml(id)}">
                    ${escapeHtml(id)}
                </option>
            `;
        })
        .join("");

    if (
        installedVersions.some(
            version => (version.id || version.version) === current
        )
    ) {
        select.value = current;
    }
}


async function loadCreateVersionOptions() {
    const select = $("create-version");
    const software = $("create-software")?.value || "vanilla";

    if (!select) {
        return;
    }

    const requestId = ++state.createVersionRequestId;

    select.innerHTML = `
        <option value="">
            Loading ${escapeHtml(softwareLabel(software))} versions…
        </option>
    `;

    try {
        const endpoint = software === "vanilla"
            ? "/api/minecraft/versions"
            : "/api/minecraft/software/versions"
                + `?software=${encodeURIComponent(software)}`;

        const result = await apiGet(endpoint);

        // Don't let an old request overwrite a newer software choice.
        if (
            requestId !== state.createVersionRequestId
            || software !== ($("create-software")?.value || "vanilla")
        ) {
            return;
        }

        populateVersionSelector(
            Array.isArray(result) ? result : []
        );
    } catch (error) {
        if (requestId !== state.createVersionRequestId) {
            return;
        }

        select.innerHTML = `
            <option value="">
                Unable to load versions
            </option>
        `;

        toast(
            "Create Server",
            error.message,
            "error"
        );
    }
}


/* ============================================================
   CREATE SERVER
   ============================================================ */

function openCreateModal() {

    const modal = $("create-modal");

    if (!modal) {
        return;
    }

    $("create-server-error").classList.add("hidden");
    $("create-server-form").reset();

    prepareCreateDialog();

    loadCreateVersionOptions();

    modal.classList.remove("hidden");

    window.setTimeout(
        () => {
            $("create-name")?.focus();
        },
        50
    );
}


function closeCreateModal() {

    $("create-modal")
        ?.classList.add(
            "hidden"
        );
}


async function createServer(
    event
) {

    event.preventDefault();

    const errorElement =
        $("create-server-error");

    errorElement.classList.add(
        "hidden"
    );

    const submit =
        $("create-submit");

    const name =
        $("create-name")
            .value
            .trim();

    const serverType =
        $("create-type")
            .value;

    const software =
        $("create-software")?.value || "vanilla";

    const version =
        $("create-version")
            .value;

    const memoryMin =
        $("create-memory-min")
            .value;

    const memoryMax =
        $("create-memory-max")
            .value;

    if (!name) {

        showCreateError(
            "Server name is required."
        );

        return;
    }

    if (
        serverType === "minecraft"
        && !version
    ) {

        showCreateError(
            "Choose an installed Minecraft version."
        );

        return;
    }

    submit.disabled =
        true;

    submit.textContent =
        "Creating…";

    try {

        const payload = {
            name,
            server_type: serverType,
            memory_min: memoryMin,
            memory_max: memoryMax,
            include_in_restart: Boolean($("create-restart") && $("create-restart").checked),
            enabled: true
        };

        if (serverType === "minecraft") {

            payload.software = software;
            payload.version = version;
            payload.whitelist = Boolean($("create-whitelist") && $("create-whitelist").checked);
            payload.max_players = $("create-max-players") ? $("create-max-players").value : "";
            payload.view_distance = $("create-view") ? $("create-view").value : "";
            payload.simulation_distance = $("create-sim") ? $("create-sim").value : "";
        }

        document
            .querySelectorAll("#create-type-fields [data-create-field]")
            .forEach(element => {
                payload[element.dataset.createField] =
                    element.type === "checkbox"
                        ? element.checked
                        : element.value;
            });

        const result =
            await apiPost(
                "/api/servers",
                payload
            );

        closeCreateModal();

        toast(
            "Server created",
            `${name} has been created successfully.`
        );

        await loadServers();

        navigate(
            `/servers/${encodeURIComponent(name)}`
        );

    } catch (error) {

        showCreateError(
            error.message
        );

    } finally {

        submit.disabled =
            false;

        submit.textContent =
            "Create Server";
    }
}


function showCreateError(
    message
) {

    const element =
        $("create-server-error");

    element.textContent =
        message;

    element.classList.remove(
        "hidden"
    );
}


/* ============================================================
   RELAY (remote access) — Phase 3 stub
   ============================================================ */

let relayPollTimer = null;

async function renderRelay() {
    const container = $("network-content");
    if (!container) { return; }
    container.dataset.built = "";

    let relay = null;
    try {
        relay = await apiGet("/api/relay");
    } catch (error) {
        relay = null;
    }
    state.relay = relay;
    container.innerHTML = relayPageHtml(relay, state.system || {});
    startRelayPolling();
}

function relayAddressFor(serverName) {
    const r = state.relay;
    if (!r || !r.addresses) { return null; }
    return r.addresses["server-" + serverName] || null;
}

function localLanAddress(server) {
    const addresses = (state.system && state.system.addresses) || [];
    const host = addresses.length ? addresses[0] : (window.location.hostname || "127.0.0.1");
    return host + ":" + String(server.port || "");
}

function serverAddressCardHtml(server) {
    const relay = relayAddressFor(server.name);
    return '<div class="server-address-card">' +
        '<div class="addr-row"><span class="addr-label">LOCAL (LAN)</span>' +
        '<code>' + escapeHtml(localLanAddress(server)) + '</code></div>' +
        '<div class="addr-row"><span class="addr-label">RELAY</span>' +
        (relay
            ? '<code>' + escapeHtml(relay) + '</code>'
            : '<em class="muted">Not connected to a relay</em>') +
        '</div></div>';
}

function relayWarningHtml() {
    return '<div class="relay-warning">' +
        '<strong>\u26a0 Opening your HostStick to the internet</strong>' +
        '<p>An online relay lets anyone reach your servers from the internet. ' +
        'Choose a strong admin password, prefer whitelists on your game servers, ' +
        'and do not change networking settings unless you understand them. ' +
        'A relay only ever routes traffic for this one HostStick.</p></div>';
}

function relayPageHtml(r, info) {
    if (!r) {
        return '<div class="detail-panel">' +
            emptyStateHtml("Relay status unavailable", "The panel could not read relay state.") +
            '</div>';
    }
    if (!r.agent_binary) {
        return '<article class="network-card network-card-wide">' +
            '<div class="network-card-header"><div><span class="eyebrow">RELAY</span><h3>Agent unavailable</h3></div>' +
            '<span class="status-pill neutral">NO BINARY</span></div>' +
            '<p class="muted">No tunnel-agent binary was found for this platform in <code>bin/</code>. ' +
            'Copy the matching <code>hoststick-agent-*</code> binary there.</p></article>';
    }

    const header = '<div class="relay-status-row">' +
        '<article class="network-card"><div class="network-card-header"><div><span class="eyebrow">REMOTE ACCESS</span>' +
        '<h3>Relay</h3></div><span class="status-pill ' + (r.connected ? '' : 'neutral') + '" id="relay-pill">' +
        (r.connected ? 'CONNECTED' : (r.agent_running ? 'CONNECTING' : 'OFFLINE')) + '</span></div>' +
        '<div class="info-grid">' +
        '<div class="info-row"><span>MODE</span><strong>' + escapeHtml(r.configured ? (r.mode === 'official' ? 'Official' : 'Self-hosted') : '\u2014') + '</strong></div>' +
        '<div class="info-row"><span>BOX ID</span><strong id="relay-boxid">' + escapeHtml(r.box_id || '\u2014') + '</strong></div>' +
        '<div class="info-row"><span>PUBLIC HOST</span><strong>' + escapeHtml(r.public_host || '\u2014') + '</strong></div>' +
        '<div class="info-row"><span>AGENT</span><strong>' + (r.agent_running ? 'running' : 'stopped') + '</strong></div>' +
        '</div></article></div>';

    if (!r.configured) {
        return header +
            '<article class="network-card network-card-wide">' +
            '<div class="network-card-header"><div><span class="eyebrow">GET ONLINE</span><h3>Set up online networking</h3></div>' +
            '<span class="status-pill neutral">OFFLINE</span></div>' +
            '<p class="muted">Run your own relay on an always-on Linux machine (free) or use the official HostStick relay. ' +
            'Players then reach your servers from anywhere \u2014 no port forwarding, and your home IP stays hidden.</p>' +
            '<div class="relay-choice">' +
            '<button class="relay-choice-btn is-official" type="button" data-relay-official>' +
            '<span class="rc-title">Official relay</span>' +
            '<span class="rc-sub">Managed \u2014 nothing to run</span></button>' +
            '<button class="relay-choice-btn is-self" type="button" data-relay-setup>' +
            '<span class="rc-title">Your own relay</span>' +
            '<span class="rc-sub">Self-hosted \u2014 free</span></button>' +
            '</div>' +
            relayOfficialNoteHtml(r) +
            relayWarningHtml() +
            '</article>' + relayLocalCardHtml(info);
    }

    return header + relayTunnelsCardHtml(r) +
        '<article class="network-card network-card-wide">' +
        '<div class="network-card-header"><div><span class="eyebrow">MANAGE</span><h3>Relay link</h3></div></div>' +
        '<div class="info-grid">' +
        '<div class="info-row"><span>RELAY</span><strong>' + escapeHtml((r.relay_host || '\u2014') + (r.relay_host ? ':' + r.relay_port : '')) + '</strong></div>' +
        '<div class="info-row"><span>MODE</span><strong>' + escapeHtml(r.mode === 'official' ? 'Official' : 'Self-hosted') + '</strong></div>' +
        '<div class="info-row"><span>REMOTE PASSWORD</span><strong>' + (r.remote_password_set ? 'set' : 'NOT SET') + '</strong></div>' +
        '<div class="info-row"><span>RECONNECTS</span><strong>' + Number(r.reconnects || 0) + '</strong></div>' +
        '</div>' +
        '<div class="relay-actions">' +
        '<button class="secondary-button" type="button" data-relay-setup>Edit settings</button>' +
        '<button class="secondary-button" type="button" data-relay-log>View agent log</button>' +
        '<button class="danger-button" type="button" data-relay-disconnect>Disconnect</button>' +
        '</div>' +
        (r.mode === 'official' ? '' :
            '<button class="relay-official-sm" type="button" data-relay-official>Switch to official relay \u2192</button>') +
        relayWarningHtml() +
        '</article>' + relayLocalCardHtml(info);
}

function relayOfficialNoteHtml(r) {
    if (r.dev_unlock) {
        return '<p class="muted">Official relay: unlocked with a developer code (for testing).</p>';
    }
    return '<p class="muted">The official relay needs a licence \u2014 payments are not wired up yet. Ask the operator for a developer code to test it.</p>';
}

function relayTunnelsCardHtml(r) {
    return '<article class="network-card network-card-wide">' +
        '<div class="network-card-header"><div><span class="eyebrow">ENDPOINTS</span><h3>Public addresses</h3></div></div>' +
        '<p class="muted">Players connect to these addresses (game servers) or open the panel address in a browser and enter the admin password.</p>' +
        '<table class="relay-table"><thead><tr><th>Tunnel</th><th>Address</th><th>Active</th><th>Data in</th></tr></thead>' +
        '<tbody id="relay-tunnels-body">' + relayTunnelRows(r) + '</tbody></table></article>';
}

const relayRateCache = {};

function relayRate(name, bytes) {
    const now = Date.now();
    const prev = relayRateCache[name];
    relayRateCache[name] = { bytes: bytes, t: now };
    if (!prev || now <= prev.t || bytes < prev.bytes) { return null; }
    const seconds = (now - prev.t) / 1000;
    if (seconds <= 0) { return null; }
    return (bytes - prev.bytes) / seconds;
}

function formatRate(bytesPerSec) {
    if (bytesPerSec === null || bytesPerSec === undefined) { return "\u2014"; }
    const b = Number(bytesPerSec);
    if (!isFinite(b) || b < 1) { return "0 B/s"; }
    if (b < 1024) { return Math.round(b) + " B/s"; }
    if (b < 1048576) { return (b / 1024).toFixed(1) + " KB/s"; }
    if (b < 1073741824) { return (b / 1048576).toFixed(1) + " MB/s"; }
    return (b / 1073741824).toFixed(2) + " GB/s";
}

function relayTunnelRows(r) {
    const tunnels = r.tunnels || [];
    if (!tunnels.length) {
        return '<tr><td colspan="4" class="muted">No tunnels yet \u2014 the agent is connecting.</td></tr>';
    }
    return tunnels.map(function (t) {
        const name = t.name === "panel" ? "Panel (admin)" : String(t.name || "").replace(/^server-/, "");
        const port = t.public_port;
        const addr = (r.public_host && port)
            ? (t.name === "panel" ? "http://" + r.public_host + ":" + port : r.public_host + ":" + port)
            : "\u2014";
        const rate = relayRate(t.name, Number(t.bytes_in || 0));
        return '<tr><td>' + escapeHtml(name) + '</td>' +
            '<td><code>' + escapeHtml(addr) + '</code></td>' +
            '<td>' + Number(t.active_conns || 0) + '</td>' +
            '<td>' + formatRate(rate) + '</td></tr>';
    }).join("");
}

function relayLocalCardHtml(info) {
    const addresses = info.addresses || (info.network && info.network.addresses) || [];
    const lanAddress = addresses.length ? addresses[0] : window.location.hostname;
    return '<article class="network-card network-card-wide">' +
        '<div class="network-card-header"><div><span class="eyebrow">LOCAL</span><h3>This HostStick (LAN)</h3></div>' +
        '<span class="status-pill neutral">LAN</span></div>' +
        '<div class="info-grid">' +
        '<div class="info-row"><span>HOSTNAME</span><strong>' + escapeHtml(info.hostname || (info.network && info.network.hostname) || '\u2014') + '</strong></div>' +
        '<div class="info-row"><span>PANEL</span><strong>http://' + escapeHtml(lanAddress) + ':64001</strong></div>' +
        '<div class="info-row"><span>GAME PORTS</span><strong>64005 and up</strong></div>' +
        '</div>' +
        '<p class="muted">On the same Wi-Fi/LAN, players and the panel work with no password and no relay.</p></article>';
}

function formatBytes(n) {
    n = Number(n || 0);
    if (n < 1024) { return n + " B"; }
    if (n < 1048576) { return (n / 1024).toFixed(1) + " KiB"; }
    if (n < 1073741824) { return (n / 1048576).toFixed(1) + " MiB"; }
    return (n / 1073741824).toFixed(2) + " GiB";
}

function startRelayPolling() {
    if (relayPollTimer) { clearInterval(relayPollTimer); }
    // Poll gently (and never while the tab is hidden) to keep tunnel churn low.
    relayPollTimer = setInterval(refreshRelayDynamic, 10000);
}

async function refreshRelayDynamic() {
    if (parseRoute().page !== "/network") {
        clearInterval(relayPollTimer);
        relayPollTimer = null;
        return;
    }
    if (document.hidden) { return; }
    let r = null;
    try { r = await apiGet("/api/relay"); } catch (error) { return; }
    state.relay = r;
    const pill = $("relay-pill");
    if (pill) {
        pill.textContent = r.connected ? "CONNECTED" : (r.agent_running ? "CONNECTING" : "OFFLINE");
        pill.className = "status-pill " + (r.connected ? "" : "neutral");
    }
    const box = $("relay-boxid");
    if (box) { box.textContent = r.box_id || "\u2014"; }
    const body = $("relay-tunnels-body");
    if (body) { body.innerHTML = relayTunnelRows(r); }
    updateConnectionAddress(state.systemInfo || {});
}

function openRelaySetup() {
    const r = state.relay || {};
    const existing = $("relay-setup-backdrop");
    if (existing) { existing.remove(); }
    document.body.insertAdjacentHTML("beforeend",
        '<div class="modal-backdrop" id="relay-setup-backdrop"><div class="modal relay-setup-modal">' +
        '<div class="modal-header"><div><span class="eyebrow">ONLINE NETWORKING</span><h2>Connect to a relay</h2></div>' +
        '<button class="icon-button" type="button" id="relay-setup-close" aria-label="Close">\u00d7</button></div>' +
        '<p class="detail-panel-description">Enter the address of the relay you installed (or the official HostStick relay). The relay installer prints the claim code once.</p>' +
        '<div class="cfg-grid">' +
        '<label class="form-field"><span>Relay address</span><input id="relay-host" type="text" placeholder="203.0.113.10 or relay.example.com" value="' + escapeHtml(r.relay_host || "") + '"></label>' +
        '<label class="form-field"><span>Relay port</span><input id="relay-port" type="number" value="' + (r.relay_port || 64002) + '"></label>' +
        '</div>' +
        '<label class="form-field"><span>Claim code</span><input id="relay-claim" type="text" placeholder="XXXX-XXXX" autocomplete="off"></label>' +
        '<label class="form-check cfg-check"><input type="checkbox" id="relay-tls"' + (r.tls === false ? "" : " checked") + '><span><strong>Encrypt the tunnel (TLS)</strong><small>Recommended. Turn off only for a relay on your own trusted network.</small></span></label>' +
        '<hr class="relay-sep">' +
        '<label class="form-field"><span>Remote admin password</span><input id="relay-pw" type="password" autocomplete="new-password" placeholder="' + (r.remote_password_set ? "Set \u2014 leave blank to keep" : "Choose a password (min 6 chars)") + '"></label>' +
        '<p class="muted">Required to open the panel over the internet (through the relay). This computer and the LAN stay open.</p>' +
        relayWarningHtml() +
        '<div class="modal-actions">' +
        '<button class="secondary-button" type="button" id="relay-setup-cancel">Cancel</button>' +
        '<button class="primary-button" type="button" id="relay-setup-connect">Connect</button>' +
        '</div>' +
        '<div class="msg" id="relay-setup-msg"></div>' +
        '</div></div>');
}

async function relaySetupConnect(btn) {
    const msg = $("relay-setup-msg");
    const host = (($("relay-host") || {}).value || "").trim();
    const port = parseInt((($("relay-port") || {}).value || "64002"), 10);
    const claim = (($("relay-claim") || {}).value || "").trim();
    const tls = $("relay-tls") ? $("relay-tls").checked : true;
    const pw = (($("relay-pw") || {}).value || "");

    if (!host) { if (msg) { msg.textContent = "Enter the relay address."; } return; }
    btn.disabled = true;
    if (msg) { msg.textContent = "Connecting\u2026"; }
    try {
        if (pw) {
            const pr = await apiPost("/api/relay/password", { password: pw });
            if (!pr.success) { throw new Error(pr.error || "Password rejected."); }
        }
        const res = await apiPost("/api/relay/connect", {
            relay_host: host, relay_port: port, claim_code: claim, tls: tls
        });
        if (!res.success) { throw new Error(res.error || "Could not connect."); }
        const b = $("relay-setup-backdrop");
        if (b) { b.remove(); }
        toast("Relay", "Connecting to the relay\u2026");
        await renderRelay();
    } catch (error) {
        if (msg) { msg.textContent = errText(error); }
        btn.disabled = false;
    }
}

function openRelayLogModal() {
    apiGet("/api/relay/log").then(function (data) {
        const existing = $("relay-log-backdrop");
        if (existing) { existing.remove(); }
        document.body.insertAdjacentHTML("beforeend",
            '<div class="modal-backdrop" id="relay-log-backdrop"><div class="modal">' +
            '<div class="modal-header"><div><span class="eyebrow">TUNNEL AGENT</span><h2>Agent log</h2></div>' +
            '<button class="icon-button" type="button" id="relay-log-close" aria-label="Close">\u00d7</button></div>' +
            '<pre class="relay-log">' + escapeHtml(data.log || "(empty)") + '</pre>' +
            '</div></div>');
    }).catch(function (error) {
        toast("Relay", errText(error), "error");
    });
}

document.addEventListener("click", async function (event) {
    if (event.target.closest("[data-relay-setup]")) {
        event.preventDefault();
        openRelaySetup();
        return;
    }
    if (event.target.closest("#relay-setup-close, #relay-setup-cancel")) {
        const b = $("relay-setup-backdrop");
        if (b) { b.remove(); }
        return;
    }
    if (event.target.closest("#relay-log-close")) {
        const b = $("relay-log-backdrop");
        if (b) { b.remove(); }
        return;
    }
    const connect = event.target.closest("#relay-setup-connect");
    if (connect) {
        event.preventDefault();
        relaySetupConnect(connect);
        return;
    }
    if (event.target.closest("[data-relay-log]")) {
        event.preventDefault();
        openRelayLogModal();
        return;
    }
    if (event.target.closest("[data-relay-official]")) {
        event.preventDefault();
        navigate("/plans");
        return;
    }
    if (event.target.closest("[data-relay-disconnect]")) {
        event.preventDefault();
        if (!window.confirm("Disconnect this HostStick from its relay?")) { return; }
        try {
            await apiPost("/api/relay/disconnect", {});
            toast("Relay", "Disconnected.");
            await renderRelay();
        } catch (error) {
            toast("Relay", errText(error), "error");
        }
    }
});


/* ============================================================
   OFFICIAL RELAY / SUPPORT  (nothing is for sale yet)
   ============================================================ */

// Fill these in once the project is published.
const HOSTSTICK_GITHUB_URL = "https://github.com/dancrafthero/HostStick";
const HOSTSTICK_YOUTUBE_URL = "";

async function renderBillingPage() {
    const container = $("billing-content");
    if (!container) { return; }
    container.innerHTML = '<div class="detail-panel">' + plansPageHtml() + '</div>';
}

function plansPageHtml() {
    const link = function (url, label) {
        return url
            ? '<a class="primary-button" href="' + escapeHtml(url) + '" target="_blank" rel="noopener">' + escapeHtml(label) + '</a> '
            : '<span class="secondary-button plans-disabled">' + escapeHtml(label) + ' \u00b7 link coming soon</span> ';
    };

    const basic = [
        "Managed relay \u2014 so you don't have to manage it yourself",
        "One random address that applies to all your servers (different ports)",
        "Maximum of 5 active server tunnels",
        "Your info stays safe; keep your internet safe and sacrifice ours instead :)",
    ];
    const plus = [
        "Everything in the Basic plan",
        "A custom address for your HostStick (e.g. yourname.hoststick.gg)",
        "Maximum of 20 active server tunnels",
        "Choose your relay server region (intended future feature)",
    ];

    const list = function (items) {
        return '<ul>' + items.map(function (f) { return '<li>' + escapeHtml(f) + '</li>'; }).join("") + '</ul>';
    };

    return '<div class="page-intro"><div><span class="eyebrow">OFFICIAL RELAY</span>' +
        '<h2>HostStick is free and open source</h2>' +
        '<p>There is no paid plan, no account and nothing to buy. HostStick runs entirely on your own ' +
        'device, and you can host your own relay for free. This page is only a look at what a hosted ' +
        'official relay <em>could</em> offer one day.</p></div></div>' +

        '<div class="detail-panel">' +
        '<h3>If HostStick takes off\u2026</h3>' +
        '<p class="muted">If HostStick gets a lot of attention and positive feedback, I would like to run an ' +
        '<strong>official, managed relay service</strong>, so people who don\'t want to run their own relay ' +
        'can still play with friends. That would be entirely optional \u2014 self-hosting stays free. If it ' +
        'ever happens, the plans would probably look like this:</p>' +
        '<div class="billing-plans">' +
        '<article class="billing-plan"><h3>Official Relay \u2014 Basic</h3>' +
        '<p class="plan-price"><strong>~$3 AUD</strong> <span>/ month</span> <em>(estimated)</em></p>' + list(basic) + '</article>' +
        '<article class="billing-plan featured"><h3>Official Relay \u2014 Plus</h3>' +
        '<p class="plan-price"><strong>~$7 AUD</strong> <span>/ month</span> <em>(estimated)</em></p>' + list(plus) + '</article>' +
        '</div>' +
        '<p class="muted billing-note">These are ideas, not offers \u2014 nothing is for sale and no payment ' +
        'area exists yet. HostStick is, and will stay, open source.</p>' +
        '</div>' +

        '<div class="detail-panel">' +
        '<h3>Help make it happen</h3>' +
        '<p class="muted">The best way to support HostStick right now is to try it, tell people, and leave ' +
        'positive feedback. A star on GitHub or a subscribe on YouTube genuinely makes a difference.</p>' +
        '<div class="plans-actions">' + link(HOSTSTICK_GITHUB_URL, "GitHub") + link(HOSTSTICK_YOUTUBE_URL, "YouTube") + '</div>' +
        '</div>';
}


/* ============================================================
   RESOURCES
   ============================================================ */

function renderResources() {

    const container =
        $("resource-details");

    if (!container) {
        return;
    }

    const info =
        state.system;

    if (!info) {

        container.innerHTML =
            emptyStateHtml(
                "Resource information unavailable",
                "Waiting for system information."
            );

        return;
    }

    const cpu =
        info.cpu
        || {};

    const overallCpu =
        numberValue(
            info.cpu_usage_percent
        );

    const cores =
        Array.isArray(
            info.cpu_cores
        )
            ? info.cpu_cores
            : [];

    const memory =
        info.memory
        || {};

    const memoryPercent =
        numberValue(
            memory.percent
        );

    const storage =
        info.storage?.hoststick
        || info.disk
        || {};

    const storagePercent =
        numberValue(
            storage.percent
        );

    const mounts =
        Array.isArray(
            info.storage?.mounts
        )
            ? info.storage.mounts
            : [];

    const uptime =
        info.uptime
        || {};

    const network =
        info.network
        || {};

    const ssid =
        network.wifi_ssid
        || "Not detected";

    container.innerHTML = `

        <article class="resource-card">

            <div class="resource-heading">

                <div>
                    <span class="eyebrow">
                        PROCESSOR
                    </span>

                    <h3>
                        ${escapeHtml(
                            cpu.processor
                            || cpu.architecture
                            || "CPU"
                        )}
                    </h3>

                    <small>
                        ${escapeHtml(
                            cpu.cpu_count
                            || cores.length
                            || "?"
                        )}
                        logical cores
                    </small>
                </div>

                <div class="resource-big-number">
                    ${formatPercent(overallCpu)}
                </div>

            </div>

            <div class="resource-progress">
                <div
                    class="resource-progress-fill"
                    style="width:${clamp(overallCpu, 0, 100)}%"
                ></div>
            </div>

            <div class="resource-info-grid" style="margin-top:15px">

                <div class="resource-info">
                    <span>ARCHITECTURE</span>
                    <strong>
                        ${escapeHtml(
                            cpu.architecture
                            || info.architecture
                            || "—"
                        )}
                    </strong>
                </div>

                <div class="resource-info">
                    <span>LOGICAL CORES</span>
                    <strong>
                        ${escapeHtml(
                            cpu.cpu_count
                            || cores.length
                            || "—"
                        )}
                    </strong>
                </div>

                <div class="resource-info">
                    <span>PER-CORE LOAD</span>
                    <strong>
                        Not sampled
                    </strong>
                </div>

            </div>

            <p class="muted" style="margin-top:10px">
                Per-core utilisation is not reported by the system monitor.
                The overall processor load above updates live.
            </p>

        </article>


        <article class="resource-card">

            <div class="resource-heading">

                <div>
                    <span class="eyebrow">
                        MEMORY
                    </span>

                    <h3>
                        System Memory
                    </h3>
                </div>

                <div class="resource-big-number">
                    ${formatPercent(memoryPercent)}
                </div>

            </div>

            <div class="resource-progress">
                <div
                    class="resource-progress-fill"
                    style="width:${clamp(memoryPercent, 0, 100)}%"
                ></div>
            </div>

            <div
                class="resource-info-grid"
                style="margin-top:15px"
            >

                <div class="resource-info">
                    <span>USED</span>
                    <strong>
                        ${formatBytes(memory.used)}
                    </strong>
                </div>

                <div class="resource-info">
                    <span>TOTAL</span>
                    <strong>
                        ${formatBytes(memory.total)}
                    </strong>
                </div>

                <div class="resource-info">
                    <span>AVAILABLE</span>
                    <strong>
                        ${formatBytes(memory.available)}
                    </strong>
                </div>

                <div class="resource-info">
                    <span>USAGE</span>
                    <strong>
                        ${formatPercent(memoryPercent)}
                    </strong>
                </div>

            </div>

        </article>


        <article class="resource-card">

            <div class="resource-heading">

                <div>
                    <span class="eyebrow">
                        HostStick
                    </span>

                    <h3>
                        HostStick Drive Storage
                    </h3>

                    <small>
                        ${escapeHtml(
                            storage.path
                            || ""
                        )}
                    </small>
                </div>

                <div class="resource-big-number">
                    ${formatPercent(storagePercent)}
                </div>

            </div>

            <div class="resource-progress">
                <div
                    class="resource-progress-fill"
                    style="width:${clamp(storagePercent, 0, 100)}%"
                ></div>
            </div>

            <div
                class="resource-info-grid"
                style="margin-top:15px"
            >

                <div class="resource-info">
                    <span>USED</span>
                    <strong>
                        ${formatBytes(storage.used)}
                    </strong>
                </div>

                <div class="resource-info">
                    <span>TOTAL</span>
                    <strong>
                        ${formatBytes(storage.total)}
                    </strong>
                </div>

                <div class="resource-info">
                    <span>FREE</span>
                    <strong>
                        ${formatBytes(storage.free)}
                    </strong>
                </div>

                <div class="resource-info">
                    <span>USAGE</span>
                    <strong>
                        ${formatPercent(storagePercent)}
                    </strong>
                </div>

            </div>

        </article>


        <article class="resource-card">

            <div class="resource-heading">

                <div>
                    <span class="eyebrow">
                        SYSTEM
                    </span>

                    <h3>
                        Host Information
                    </h3>
                </div>

            </div>

            <div class="resource-info-grid">

                <div class="resource-info">
                    <span>HOSTNAME</span>
                    <strong>
                        ${escapeHtml(
                            info.hostname
                            || "—"
                        )}
                    </strong>
                </div>

                <div class="resource-info">
                    <span>ARCHITECTURE</span>
                    <strong>
                        ${escapeHtml(
                            info.architecture
                            || cpu.architecture
                            || "—"
                        )}
                    </strong>
                </div>

                <div class="resource-info">
                    <span>KERNEL</span>
                    <strong>
                        ${escapeHtml(
                            info.kernel
                            || "—"
                        )}
                    </strong>
                </div>

                <div class="resource-info">
                    <span>OPERATING SYSTEM</span>
                    <strong>
                        ${escapeHtml(
                            info.os
                            || "—"
                        )}
                    </strong>
                </div>

                <div class="resource-info">
                    <span>UPTIME</span>
                    <strong>
                        ${escapeHtml(
                            uptime.formatted
                            || formatUptime(
                                uptime.seconds
                            )
                        )}
                    </strong>
                </div>

                <div class="resource-info">
                    <span>WI-FI</span>
                    <strong>
                        ${escapeHtml(ssid)}
                    </strong>
                </div>

            </div>

        </article>
    `;
}


/* ============================================================
   GLOBAL REFRESH
   ============================================================ */

async function refreshAll() {

    await Promise.all([
        loadSystem(),
        loadServers()
    ]);

    const route =
        parseRoute();

    if (
        route.page === "/minecraft"
    ) {

        await loadVersions();
    }

    if (
        route.page === "/backups"
    ) {

        await renderBackupsPage();
    }

    if (
        route.server !== null
    ) {

        renderServerDetail(
            route.server
        );
    }
}


/* ============================================================
   EVENT WIRING
   ============================================================ */

document.addEventListener(
    "click",
    event => {

        const link =
            event.target.closest(
                "a[href]"
            );

        if (!link) {
            return;
        }

        const href =
            link.getAttribute(
                "href"
            );

        if (
            !href
            || link.hasAttribute("download")
            || href.startsWith("#")
            || href.startsWith("http://")
            || href.startsWith("https://")
        ) {
            return;
        }

        event.preventDefault();

        navigate(
            href
        );
    }
);


$("refresh-button")
    ?.addEventListener(
        "click",
        async () => {

            const button =
                $("refresh-button");

            button.disabled =
                true;

            try {

                await refreshAll();

                toast(
                    "HostStick",
                    "Dashboard refreshed."
                );

            } finally {

                button.disabled =
                    false;
            }
        }
    );


$("quick-create")
    ?.addEventListener(
        "click",
        openCreateModal
    );


$("hero-new-server")
    ?.addEventListener(
        "click",
        openCreateModal
    );


document.addEventListener(
    "click",
    function (event) {

        if (event.target.closest("[data-get-started]")) {

            event.preventDefault();

            openCreateModal();
        }
    }
);


$("servers-new-button")
    ?.addEventListener(
        "click",
        openCreateModal
    );


$("modal-close")
    ?.addEventListener(
        "click",
        closeCreateModal
    );


$("modal-cancel")
    ?.addEventListener(
        "click",
        closeCreateModal
    );


$("create-server-form")
    ?.addEventListener(
        "submit",
        createServer
    );


$("create-modal")
    ?.addEventListener(
        "click",
        event => {

            if (
                event.target.id
                === "create-modal"
            ) {

                closeCreateModal();
            }
        }
    );


$("minecraft-refresh")
    ?.addEventListener(
        "click",
        () => {
            refreshMinecraftVersions();
        }
    );


$("version-software-filter")
    ?.addEventListener(
        "change",
        () => {
            state.versionsLoaded = false;
            loadVersions(true);
        }
    );


$("create-software")
    ?.addEventListener(
        "change",
        () => {
            loadCreateVersionOptions();
        }
    );


$("version-search")
    ?.addEventListener(
        "input",
        renderVersions
    );


$("show-snapshots")
    ?.addEventListener(
        "change",
        () => {

            state.versionsLoaded =
                false;

            loadVersions();
        }
    );


$("mobile-menu")
    ?.addEventListener(
        "click",
        () => {

            document.body.classList.toggle(
                "sidebar-open"
            );
        }
    );


/* Close mobile sidebar after navigation */

document.querySelectorAll(
    ".nav-item"
).forEach(
    item => {

        item.addEventListener(
            "click",
            () => {

                document.body.classList.remove(
                    "sidebar-open"
                );
            }
        );
    }
);


/* ============================================================
   STARTUP
   ============================================================ */

async function startup() {

    // Remote (relay) access needs the panel password, per browser tab.
    if (isRemotePanel()) {
        let ok = false;
        const token = remoteToken();
        if (token) {
            try {
                const response = await fetch("/api/remote/status", {
                    headers: { "X-HostStick-Token": token }
                });
                const data = await response.json();
                ok = !!data.authenticated;
            } catch (error) { ok = false; }
        }
        if (!ok) { setRemoteToken(""); showRemoteLogin(); return; }
    }

    $("connection-address").textContent =
        `${window.location.hostname || "127.0.0.1"}:${window.location.port || "64001"}`;

    renderRoute();

    if (isRemotePanel()) {
        const bottom = document.querySelector(".sidebar-bottom");
        if (bottom && !bottom.querySelector(".remote-signout")) {
            const link = document.createElement("a");
            link.href = "#";
            link.className = "nav-item remote-signout";
            link.innerHTML = '<span class="nav-icon">\u23fb</span><span>Sign out</span>';
            link.addEventListener("click", function (event) {
                event.preventDefault();
                setRemoteToken("");
                window.location.reload();
            });
            bottom.appendChild(link);
        }
    }

    await refreshAll();

    state.refreshTimer =
        window.setInterval(
            async () => {

                await loadSystem();
                await loadServers();

            },
            5000
        );
}


/* ============================================================
   SERVER MANAGEMENT FEATURES
   Dialogs, file manager, backups, players, delete server,
   server memory display, port-change notices, system field fixes.
   ============================================================ */

state.portNotices = {};

state.fm = {
    server: null,
    path: "",
    entries: [],
    loading: false,
    error: "",
    editor: null
};

const STATEFUL_DETAIL_TABS = new Set([
    "files",
    "backups"
]);

const FM_BINARY_EXTENSIONS = new Set([
    "jar", "zip", "gz", "tgz", "bz2", "xz", "7z", "rar",
    "dat", "dat_old", "mca", "mcr", "nbt", "mcc",
    "png", "jpg", "jpeg", "gif", "webp", "ico", "bmp",
    "class", "so", "dll", "exe", "bin", "db", "sqlite",
    "ogg", "mp3", "wav", "mp4", "pdf", "ttf", "otf",
    "woff", "woff2", "lock"
]);

const MAX_UPLOAD_BYTES = 512 * 1024 * 1024;


/* ------------------------------------------------------------
   Extra API helpers
   ------------------------------------------------------------ */

async function apiDelete(path) {

    const response = await fetch(
        path,
        {
            method: "DELETE",
            cache: "no-store",
            headers: {
                "Accept": "application/json"
            }
        }
    );

    let data;

    try {
        data = await response.json();
    } catch {
        data = {};
    }

    if (!response.ok) {
        throw new Error(
            data.error
            || `Request failed (${response.status})`
        );
    }

    return data;
}


async function apiUpload(path, file) {

    const response = await fetch(
        path,
        {
            method: "POST",
            cache: "no-store",
            headers: {
                "Content-Type": "application/octet-stream",
                "Accept": "application/json"
            },
            body: file
        }
    );

    let data;

    try {
        data = await response.json();
    } catch {
        data = {};
    }

    if (!response.ok) {
        throw new Error(
            data.error
            || `Upload failed (${response.status})`
        );
    }

    return data;
}


function serverApi(name, suffix = "") {

    return `/api/servers/${encodeURIComponent(name)}${suffix}`;
}


function serverIsBusy(server) {

    return (
        server
        && [
            "RUNNING",
            "STARTING",
            "STOPPING"
        ].includes(
            String(server.state).toUpperCase()
        )
    );
}


function formatDateTime(seconds) {

    const value = Number(seconds);

    if (!Number.isFinite(value) || value <= 0) {
        return "—";
    }

    return new Date(value * 1000).toLocaleString();
}


/* ------------------------------------------------------------
   System field normalisation
   (backend names -> names the panel renderers read)
   ------------------------------------------------------------ */

function normaliseSystem(info) {

    if (!info || typeof info !== "object") {
        return info;
    }

    const memory = info.memory || {};

    memory.percent ??= memory.usage_percent;
    memory.used ??= memory.used_bytes;
    memory.total ??= memory.total_bytes;
    memory.available ??= memory.available_bytes;

    info.memory = memory;

    for (const key of ["disk", "storage"]) {

        const disk = info[key];

        if (disk && typeof disk === "object") {

            disk.percent ??= disk.usage_percent;
            disk.used ??= disk.used_bytes;
            disk.total ??= disk.total_bytes;
            disk.free ??= disk.free_bytes;
        }
    }

    if (!info.uptime || typeof info.uptime !== "object") {

        info.uptime = {
            seconds: info.hoststick_uptime_seconds
                ?? info.hoststick?.uptime_seconds,
            formatted: info.hoststick_uptime
                ?? info.hoststick?.uptime
        };
    }

    if (!info.cpu || typeof info.cpu !== "object") {

        info.cpu = {
            processor: info.architecture,
            architecture: info.architecture,
            cpu_count: Array.isArray(info.cpu_cores)
                ? info.cpu_cores.length
                : undefined
        };
    }

    return info;
}


/* ------------------------------------------------------------
   Server memory and port notices
   ------------------------------------------------------------ */

function formatServerMemory(server) {

    const memory = server.memory || {};

    const maxBytes = numberValue(
        server.memory_max_bytes ?? memory.max_bytes
    );

    const usedBytes = numberValue(
        server.memory_used_bytes ?? memory.used_bytes
    );

    const maxText = maxBytes > 0
        ? formatBytes(maxBytes)
        : (server.memory_max || "—");

    if (serverIsRunning(server)) {
        return `${formatBytes(usedBytes)} / ${maxText}`;
    }

    return `— / ${maxText}`;
}


function recordPortChanges(name, result) {

    const changes = result?.port_changes;

    if (!Array.isArray(changes) || !changes.length) {
        return;
    }

    state.portNotices[name] = changes;

    toast(
        "Port changed",
        changes.map(describePortChange).join(" "),
        "warning"
    );
}


function describePortChange(change) {

    const label = String(change.type) === "management"
        ? "Management port"
        : "Game port";

    const reason = change.reason
        ? ` (${change.reason})`
        : "";

    return (
        `${label} ${change.old} was unavailable${reason}. `
        + `HostStick moved it to ${change.new}.`
    );
}


function portNoticeHtml(name) {

    const changes = state.portNotices[name];

    if (!Array.isArray(changes) || !changes.length) {
        return "";
    }

    return `
        <div class="notice notice-warning">
            <div>
                <strong>⚠ Port changed</strong>
                ${changes.map(
                    change => `<p>${escapeHtml(describePortChange(change))}</p>`
                ).join("")}
            </div>
            <button
                class="secondary-button"
                type="button"
                data-dismiss-port-notice="${escapeHtml(name)}"
            >
                Dismiss
            </button>
        </div>
    `;
}


/* ------------------------------------------------------------
   Dialogs
   ------------------------------------------------------------ */

let activeDialog = null;

/*
   openDialog({
       eyebrow, title, message (trusted HTML),
       fields: [{name, label, value, placeholder, hint, type}],
       confirmText   - text the user must type to enable confirm
       confirmLabel, busyLabel, danger,
       submit        - async (values) => {} ; throw to show an error
   })
   Resolves with the field values on success, or null if cancelled.
*/
function openDialog(config) {

    return new Promise(resolve => {

        if (activeDialog) {
            activeDialog.cancel();
        }

        const backdrop = document.createElement("div");
        backdrop.className = "modal-backdrop";

        const fields = (config.fields || []).map(field => {

            const name = escapeHtml(field.name);
            const hint = field.hint
                ? `<small>${escapeHtml(field.hint)}</small>`
                : "";

            if (field.type === "checkbox") {

                return `
                    <label class="form-check">
                        <input
                            type="checkbox"
                            name="${name}"
                            ${field.value ? "checked" : ""}
                        >
                        <span>${escapeHtml(field.label)}</span>
                    </label>
                `;
            }

            return `
                <label class="form-field">
                    <span>${escapeHtml(field.label)}</span>
                    <input
                        type="text"
                        name="${name}"
                        value="${escapeHtml(field.value ?? "")}"
                        placeholder="${escapeHtml(field.placeholder ?? "")}"
                        autocomplete="off"
                        spellcheck="false"
                    >
                    ${hint}
                </label>
            `;
        }).join("");

        const confirmField = config.confirmText
            ? `
                <label class="form-field">
                    <span>
                        Type
                        <code>${escapeHtml(config.confirmText)}</code>
                        to confirm
                    </span>
                    <input
                        type="text"
                        name="__confirm"
                        autocomplete="off"
                        spellcheck="false"
                    >
                </label>
            `
            : "";

        backdrop.innerHTML = `
            <form class="modal sb-dialog">

                <div class="modal-header">
                    <div>
                        <span class="eyebrow">
                            ${escapeHtml(config.eyebrow || "HostStick")}
                        </span>
                        <h2>${escapeHtml(config.title || "")}</h2>
                    </div>

                    <button
                        class="icon-button"
                        type="button"
                        data-dialog-cancel
                        aria-label="Close"
                    >×</button>
                </div>

                ${config.message
                    ? `<div class="dialog-message">${config.message}</div>`
                    : ""}

                ${fields}
                ${confirmField}

                <div class="form-error hidden"></div>

                <div class="modal-actions">
                    <button
                        class="secondary-button"
                        type="button"
                        data-dialog-cancel
                    >
                        ${escapeHtml(config.cancelLabel || "Cancel")}
                    </button>

                    <button
                        class="${config.danger ? "danger-button" : "primary-button"}"
                        type="submit"
                        data-dialog-submit
                    >
                        ${escapeHtml(config.confirmLabel || "Confirm")}
                    </button>
                </div>

            </form>
        `;

        document.body.appendChild(backdrop);

        const form = backdrop.querySelector("form");
        const errorBox = backdrop.querySelector(".form-error");
        const submitButton = backdrop.querySelector("[data-dialog-submit]");

        let busy = false;
        let finished = false;

        function readValues() {

            const values = {};

            for (const input of form.elements) {

                if (!input.name || input.name === "__confirm") {
                    continue;
                }

                values[input.name] = input.type === "checkbox"
                    ? input.checked
                    : input.value;
            }

            return values;
        }

        function finish(result) {

            if (finished) {
                return;
            }

            finished = true;

            document.removeEventListener("keydown", onKey, true);
            backdrop.remove();

            if (activeDialog === handle) {
                activeDialog = null;
            }

            resolve(result);
        }

        function onKey(event) {

            if (event.key === "Escape" && !busy) {
                event.preventDefault();
                finish(null);
            }
        }

        const handle = {
            cancel: () => finish(null)
        };

        activeDialog = handle;

        document.addEventListener("keydown", onKey, true);

        backdrop.addEventListener("click", event => {

            if (event.target.closest("[data-dialog-cancel]") && !busy) {
                finish(null);
            }
        });

        if (config.confirmText) {

            const confirmInput = form.elements["__confirm"];

            submitButton.disabled = true;

            confirmInput.addEventListener("input", () => {
                submitButton.disabled =
                    confirmInput.value.trim() !== config.confirmText;
            });
        }

        form.addEventListener("submit", async event => {

            event.preventDefault();

            if (busy) {
                return;
            }

            const values = readValues();

            errorBox.classList.add("hidden");

            if (!config.submit) {
                finish(values);
                return;
            }

            busy = true;
            submitButton.disabled = true;

            const originalLabel = submitButton.textContent;

            submitButton.textContent =
                config.busyLabel || "Working…";

            try {

                await config.submit(values);

                finish(values);

            } catch (error) {

                busy = false;
                submitButton.disabled = false;
                submitButton.textContent = originalLabel;

                errorBox.textContent = error.message;
                errorBox.classList.remove("hidden");
            }
        });

        const first = form.querySelector(
            "input[type=text]:not([name='__confirm']), input[name='__confirm']"
        );

        if (first) {
            first.focus();
            first.select?.();
        }
    });
}


/* ------------------------------------------------------------
   Players
   ------------------------------------------------------------ */

async function loadPlayers(name) {

    const container = $("server-players");

    if (!container) {
        return;
    }

    const server = findServer(name);

    if (!serverIsRunning(server)) {

        container.innerHTML = emptyStateHtml(
            "Server is offline",
            "Start the server to see who is online."
        );

        return;
    }

    container.innerHTML = emptyStateHtml(
        "Checking players…",
        "Contacting the server management API."
    );

    try {

        const data = await apiGet(
            serverApi(name, "/management/players")
        );

        if (!$("server-players")) {
            return;
        }

        const players = extractPlayers(data);

        if (!players.length) {

            container.innerHTML = emptyStateHtml(
                "No players online",
                "The server is reachable but nobody is connected."
            );

            return;
        }

        container.innerHTML = `
            <div class="players-count">
                Players online: <strong>${players.length}</strong>
            </div>

            <div class="player-list">
                ${players.map(player => {

                    const isText = typeof player === "string";

                    const playerName = isText
                        ? player
                        : (
                            player.name
                            || player.username
                            || player.player?.name
                            || "Unknown"
                        );

                    const uuid = isText
                        ? ""
                        : (
                            player.id
                            || player.uuid
                            || player.player?.id
                            || ""
                        );

                    return `
                        <div class="player-card">
                            <div class="player-avatar">
                                ${escapeHtml(
                                    String(playerName).slice(0, 1).toUpperCase()
                                )}
                            </div>
                            <div>
                                <strong>${escapeHtml(playerName)}</strong>
                                ${uuid
                                    ? `<small>UUID: ${escapeHtml(uuid)}</small>`
                                    : ""}
                            </div>
                        </div>
                    `;
                }).join("")}
            </div>
        `;

    } catch (error) {

        if (!$("server-players")) {
            return;
        }

        container.innerHTML = emptyStateHtml(
            "Management API unavailable",
            error.message
        );
    }
}


/* ------------------------------------------------------------
   Overview extras: memory, uptime, danger zone
   ------------------------------------------------------------ */

function overviewExtrasHtml(server) {

    const busy = serverIsBusy(server);

    return `
        <div class="info-row">
            <span>MEMORY IN USE</span>
            <strong>${escapeHtml(formatServerMemory(server))}</strong>
        </div>

        <div class="info-row">
            <span>UPTIME</span>
            <strong>
                ${escapeHtml(
                    serverIsRunning(server)
                        ? (server.uptime || "—")
                        : "Not running"
                )}
            </strong>
        </div>
    `;
}


function installCardHtml(server) {
    const entry = gameEntry(serverTypeOf(server)) || {};

    if (!entry.appid) {
        return "";
    }

    return '<div class="detail-panel install-card" id="install-card"></div>';
}


function installCardBody(info, name) {
    const job = info.job || {};
    const running = job.state === "running";
    const log = Array.isArray(job.log) ? job.log : [];

    const status = info.installed
        ? "Server files are installed."
        : "Server files are not installed yet. Install them before starting the server.";

    let action;

    if (running) {
        action = '<button class="primary-button" type="button" disabled>Installing…</button>';
    } else if (info.installed) {
        action = '<button class="secondary-button" type="button" data-install-start="' +
            escapeHtml(name) + '">Update server files</button>';
    } else {
        action = '<button class="primary-button" type="button" data-install-start="' +
            escapeHtml(name) + '">Install server files</button>';
    }

    const logHtml = log.length
        ? '<pre class="install-log">' + escapeHtml(log.slice(-12).join("\n")) + '</pre>'
        : "";

    return '<h3>Server files</h3>' +
        '<p class="detail-panel-description">' + escapeHtml(status) + '</p>' +
        '<div class="install-actions">' + action +
        '<span class="install-meta">Steam app ' + escapeHtml(String(info.appid || "—")) +
        (job.state === "error" ? " · last attempt failed" : "") + '</span></div>' +
        logHtml;
}


async function refreshInstallCard(name) {
    const host = document.getElementById("install-card");

    if (!host) {
        return;
    }

    let info;

    try {
        info = await apiGet(serverApi(name, "/install"));
    } catch (error) {
        host.innerHTML = "";
        return;
    }

    if (!document.getElementById("install-card")) {
        return;
    }

    host.innerHTML = installCardBody(info, name);

    if (info.job && info.job.state === "running") {
        window.setTimeout(function () {
            if (state.currentServer === name && state.currentServerTab === "overview") {
                refreshInstallCard(name);
            }
        }, 2000);
    }
}


function dangerZoneHtml(server) {

    const busy = serverIsBusy(server);

    return `
        <div class="danger-zone">

            <div class="danger-zone-row">

                <div>
                    <strong>Delete Server</strong>
                    <p>
                        Permanently removes this server and its files.
                    </p>
                    ${busy
                        ? `<p class="danger-zone-note">
                               Stop the server before deleting it.
                           </p>`
                        : ""}
                </div>

                <button
                    class="danger-button"
                    type="button"
                    data-delete-server="${escapeHtml(server.name)}"
                    ${busy ? "disabled" : ""}
                >
                    Delete Server
                </button>

            </div>

        </div>
    `;
}


async function deleteServerFlow(name) {

    const server = findServer(name);

    if (serverIsBusy(server)) {

        toast(
            "Cannot delete",
            "Stop the server before deleting it.",
            "error"
        );

        return;
    }

    const deleted = await openDialog({
        eyebrow: "DANGER ZONE",
        title: "Delete server?",
        danger: true,
        confirmLabel: "Delete Server",
        busyLabel: "Deleting…",
        confirmText: name,
        message: `
            <p>
                This permanently deletes
                <strong>${escapeHtml(name)}</strong>
                and its entire server folder, including:
            </p>
            <ul class="dialog-list">
                <li>server.json and server.properties</li>
                <li>world data</li>
                <li>mods and plugins</li>
                <li>logs</li>
                <li>everything else in the folder</li>
            </ul>
            <p>
                Existing backups of this server are not deleted.
                This cannot be undone.
            </p>
        `,
        submit: async () => {
            await apiDelete(serverApi(name));
        }
    });

    if (!deleted) {
        return;
    }

    toast("Server deleted", name);

    delete state.portNotices[name];

    if (state.fm.server === name) {
        state.fm = {
            server: null, path: "", entries: [],
            loading: false, error: "", editor: null
        };
    }

    stopConsolePolling();

    state.currentServer = null;
    state.detailRendered = null;

    await loadServers();

    navigate("/servers");
}


/* ------------------------------------------------------------
   File manager
   ------------------------------------------------------------ */

function fmJoin(base, name) {

    return base ? `${base}/${name}` : name;
}


function fmParent(path) {

    const parts = String(path || "").split("/").filter(Boolean);

    parts.pop();

    return parts.join("/");
}


function fmExtension(name) {

    const index = String(name).lastIndexOf(".");

    return index >= 0
        ? String(name).slice(index + 1).toLowerCase()
        : "";
}


function fmValidName(name) {

    const value = String(name || "").trim();

    if (!value) {
        throw new Error("A name is required.");
    }

    if (value === "." || value === ".." || /[\\/]/.test(value)) {
        throw new Error("Names cannot contain slashes or be '.' or '..'.");
    }

    return value;
}


function renderFilesTab(server) {

    const container = $("server-detail-tab-content");

    if (!container) {
        return;
    }

    if (state.fm.server !== server.name) {

        state.fm = {
            server: server.name,
            path: "",
            entries: [],
            loading: false,
            error: "",
            editor: null
        };
    }

    state.fm.editor = null;

    container.innerHTML = `
        <div class="detail-panel fm-panel" id="fm-root">

            <h3>Server Files</h3>

            <p class="detail-panel-description">
                Browse and edit files inside this server's folder.
                Nothing outside the folder can be reached.
            </p>

            <div id="fm-browser">

                <div class="fm-toolbar">

                    <nav class="fm-breadcrumbs" id="fm-breadcrumbs"></nav>

                    <div class="fm-actions">
                        <button class="secondary-button" type="button"
                            data-fm-action="new-file">+ New File</button>
                        <button class="secondary-button" type="button"
                            data-fm-action="new-folder">+ New Folder</button>
                        <button class="secondary-button" type="button"
                            data-fm-action="upload">↑ Upload</button>
                        <button class="icon-button" type="button"
                            data-fm-action="refresh" title="Refresh"
                            aria-label="Refresh">↻</button>
                    </div>

                </div>

                <input type="file" id="fm-upload-input" multiple hidden>

                <div id="fm-list" class="fm-list">
                    ${emptyStateHtml("Loading files…", "")}
                </div>

            </div>

            <div id="fm-editor" class="fm-editor" hidden></div>

        </div>
    `;

    fmLoad(server.name, state.fm.path);
}


async function fmLoad(name, path) {

    if (!$("fm-list")) {
        return;
    }

    state.fm.loading = true;

    try {

        const data = await apiGet(
            serverApi(name, `/files?path=${encodeURIComponent(path)}`)
        );

        if (state.fm.server !== name) {
            return;
        }

        state.fm.path = data.path || "";
        state.fm.entries = Array.isArray(data.entries)
            ? data.entries
            : [];
        state.fm.error = "";

    } catch (error) {

        if (state.fm.server !== name) {
            return;
        }

        state.fm.error = error.message;
    }

    state.fm.loading = false;

    fmRenderList();
}


function fmRenderList() {

    const list = $("fm-list");
    const crumbs = $("fm-breadcrumbs");

    if (!list || !crumbs) {
        return;
    }

    const fm = state.fm;

    const segments = fm.path.split("/").filter(Boolean);

    let accumulated = "";

    crumbs.innerHTML = `
        <button type="button" class="fm-crumb" data-fm-nav="">
            ${escapeHtml(fm.server)}
        </button>
        ${segments.map(segment => {

            accumulated = fmJoin(accumulated, segment);

            return `
                <span class="fm-sep">/</span>
                <button type="button" class="fm-crumb"
                    data-fm-nav="${escapeHtml(accumulated)}">
                    ${escapeHtml(segment)}
                </button>
            `;
        }).join("")}
    `;

    if (fm.error) {

        list.innerHTML = `
            ${emptyStateHtml("Unable to load files", fm.error)}
            <div class="fm-error-actions">
                <button class="secondary-button" type="button"
                    data-fm-nav="">Go to server root</button>
            </div>
        `;

        return;
    }

    const rows = [];

    if (fm.path) {

        rows.push(`
            <div class="fm-row">
                <button type="button" class="fm-name"
                    data-fm-nav="${escapeHtml(fmParent(fm.path))}">
                    <span class="fm-icon">↰</span>
                    <span class="fm-label">..</span>
                </button>
            </div>
        `);
    }

    for (const entry of fm.entries) {

        const isDir = entry.type === "directory";

        const downloadHref = serverApi(
            fm.server,
            `/download?path=${encodeURIComponent(entry.path)}`
        );

        rows.push(`
            <div class="fm-row">

                <button type="button" class="fm-name"
                    data-fm-open="${escapeHtml(entry.path)}"
                    data-fm-kind="${escapeHtml(entry.type)}"
                    data-fm-size="${numberValue(entry.size_bytes)}">
                    <span class="fm-icon">${isDir ? "▸" : "▤"}</span>
                    <span class="fm-label">${escapeHtml(entry.name)}</span>
                </button>

                <span class="fm-size">
                    ${isDir ? "" : escapeHtml(formatBytes(entry.size_bytes))}
                </span>

                <span class="fm-date">
                    ${escapeHtml(formatDateTime(entry.modified_at))}
                </span>

                <span class="fm-row-actions">

                    ${isDir ? "" : `
                        <a class="icon-button" href="${downloadHref}"
                            download title="Download"
                            aria-label="Download">↓</a>
                    `}

                    <button class="icon-button" type="button"
                        data-fm-action="rename"
                        data-fm-target="${escapeHtml(entry.path)}"
                        title="Rename" aria-label="Rename">✎</button>

                    <button class="icon-button fm-delete" type="button"
                        data-fm-action="delete"
                        data-fm-target="${escapeHtml(entry.path)}"
                        data-fm-kind="${escapeHtml(entry.type)}"
                        title="Delete" aria-label="Delete">×</button>

                </span>

            </div>
        `);
    }

    if (!fm.entries.length) {

        rows.push(`
            <div class="fm-empty">This folder is empty.</div>
        `);
    }

    list.innerHTML = rows.join("");
}


function fmNavigate(path) {

    state.fm.path = path;

    fmLoad(state.fm.server, path);
}


async function fmOpenFile(path, size) {

    const name = state.fm.server;
    const baseName = path.split("/").pop();

    if (FM_BINARY_EXTENSIONS.has(fmExtension(baseName))) {

        toast(
            "Not a text file",
            `${baseName} looks like a binary file. Use the download button instead.`,
            "error"
        );

        return;
    }

    if (size > 4 * 1024 * 1024) {

        toast(
            "File too large",
            `${baseName} is larger than the 4 MiB editor limit. Download it instead.`,
            "error"
        );

        return;
    }

    try {

        const data = await apiGet(
            serverApi(name, `/file?path=${encodeURIComponent(path)}`)
        );

        if (state.fm.server !== name || !$("fm-editor")) {
            return;
        }

        const content = String(data.content ?? "");

        if (content.includes("\uFFFD") || content.includes("\u0000")) {

            toast(
                "Not a text file",
                `${baseName} contains non-text data and can't be safely edited here.`,
                "error"
            );

            return;
        }

        fmShowEditor(path, content);

    } catch (error) {

        toast("Unable to open file", error.message, "error");
    }
}


function fmShowEditor(path, content) {

    const editor = $("fm-editor");
    const browser = $("fm-browser");

    if (!editor || !browser) {
        return;
    }

    const server = findServer(state.fm.server);

    state.fm.editor = {
        path,
        original: content
    };

    editor.innerHTML = `
        <div class="fm-editor-bar">

            <div>
                <span class="eyebrow">EDITING</span>
                <strong class="fm-editor-path">${escapeHtml(path)}</strong>
            </div>

            <div class="fm-actions">
                <span class="fm-dirty" id="fm-dirty"></span>
                <button class="secondary-button" type="button"
                    data-fm-action="editor-close">Close</button>
                <button class="primary-button" type="button"
                    data-fm-action="editor-save">Save</button>
            </div>

        </div>

        ${serverIsRunning(server) ? `
            <div class="notice notice-warning">
                <div>
                    This server is running. Most changes only take
                    effect after a restart.
                </div>
            </div>
        ` : ""}

        <textarea id="fm-editor-text" class="fm-textarea"
            spellcheck="false" wrap="off"></textarea>
    `;

    const textarea = $("fm-editor-text");

    textarea.value = content;

    textarea.addEventListener("input", fmUpdateDirty);

    textarea.addEventListener("keydown", event => {

        if ((event.ctrlKey || event.metaKey) && event.key === "s") {
            event.preventDefault();
            fmSaveEditor();
        }
    });

    browser.hidden = true;
    editor.hidden = false;

    textarea.focus();
}


function fmEditorDirty() {

    const textarea = $("fm-editor-text");

    return Boolean(
        state.fm.editor
        && textarea
        && textarea.value !== state.fm.editor.original
    );
}


function fmUpdateDirty() {

    const indicator = $("fm-dirty");

    if (indicator) {
        indicator.textContent = fmEditorDirty()
            ? "Unsaved changes"
            : "";
    }
}


async function fmSaveEditor() {

    const textarea = $("fm-editor-text");

    if (!state.fm.editor || !textarea) {
        return;
    }

    const path = state.fm.editor.path;
    const content = textarea.value;

    try {

        await apiPost(
            serverApi(state.fm.server, "/file"),
            { path, content }
        );

        state.fm.editor.original = content;

        fmUpdateDirty();

        toast("File saved", path);

    } catch (error) {

        toast("Save failed", error.message, "error");
    }
}


async function fmCloseEditor() {

    if (fmEditorDirty()) {

        const discard = await openDialog({
            eyebrow: "UNSAVED CHANGES",
            title: "Discard changes?",
            danger: true,
            confirmLabel: "Discard",
            message: "<p>You have unsaved changes in this file.</p>"
        });

        if (!discard) {
            return;
        }
    }

    state.fm.editor = null;

    const editor = $("fm-editor");
    const browser = $("fm-browser");

    if (editor) {
        editor.hidden = true;
        editor.innerHTML = "";
    }

    if (browser) {
        browser.hidden = false;
    }

    fmLoad(state.fm.server, state.fm.path);
}


async function fmAction(action, target, kind) {

    const name = state.fm.server;

    if (!name) {
        return;
    }

    const server = findServer(name);

    if (action === "refresh") {
        fmLoad(name, state.fm.path);
        return;
    }

    if (action === "editor-save") {
        fmSaveEditor();
        return;
    }

    if (action === "editor-close") {
        fmCloseEditor();
        return;
    }

    if (action === "upload") {
        $("fm-upload-input")?.click();
        return;
    }

    if (action === "new-file" || action === "new-folder") {

        const isFile = action === "new-file";

        await openDialog({
            eyebrow: "FILE MANAGER",
            title: isFile ? "New file" : "New folder",
            confirmLabel: "Create",
            busyLabel: "Creating…",
            fields: [{
                name: "name",
                label: isFile ? "File name" : "Folder name",
                placeholder: isFile ? "example.txt" : "new-folder"
            }],
            submit: async values => {

                const entryName = fmValidName(values.name);

                if (state.fm.entries.some(entry => entry.name === entryName)) {
                    throw new Error(`"${entryName}" already exists here.`);
                }

                await apiPost(
                    serverApi(
                        name,
                        isFile ? "/create-file" : "/create-directory"
                    ),
                    {
                        path: fmJoin(state.fm.path, entryName),
                        content: ""
                    }
                );
            }
        }) && fmLoad(name, state.fm.path);

        return;
    }

    if (action === "rename") {

        const currentName = target.split("/").pop();

        const renamed = await openDialog({
            eyebrow: "FILE MANAGER",
            title: "Rename",
            confirmLabel: "Rename",
            busyLabel: "Renaming…",
            fields: [{
                name: "name",
                label: "New name",
                value: currentName
            }],
            submit: async values => {

                const newName = fmValidName(values.name);

                if (newName === currentName) {
                    return;
                }

                await apiPost(
                    serverApi(name, "/rename"),
                    { path: target, new_name: newName }
                );
            }
        });

        if (renamed) {
            fmLoad(name, state.fm.path);
        }

        return;
    }

    if (action === "delete") {

        const isDir = kind === "directory";
        const label = target.split("/").pop();

        const deleted = await openDialog({
            eyebrow: "FILE MANAGER",
            title: isDir ? "Delete folder?" : "Delete file?",
            danger: true,
            confirmLabel: "Delete",
            busyLabel: "Deleting…",
            message: `
                <p>
                    <strong>${escapeHtml(label)}</strong>
                    ${isDir
                        ? "and everything inside it will be permanently deleted."
                        : "will be permanently deleted."}
                </p>
                ${serverIsRunning(server)
                    ? "<p>This server is running — deleting files it is using can corrupt it.</p>"
                    : ""}
                <p>This cannot be undone.</p>
            `,
            submit: async () => {
                await apiDelete(
                    serverApi(name, `/file?path=${encodeURIComponent(target)}`)
                );
            }
        });

        if (deleted) {
            fmLoad(name, state.fm.path);
        }
    }
}


async function fmUploadFiles(files) {

    const name = state.fm.server;

    const list = Array.from(files || []);

    if (!name || !list.length) {
        return;
    }

    let uploaded = 0;

    for (const file of list) {

        if (file.size > MAX_UPLOAD_BYTES) {

            toast(
                "Upload skipped",
                `${file.name} is larger than the 512 MiB limit.`,
                "error"
            );

            continue;
        }

        try {

            const targetName = fmValidName(file.name);

            if (state.fm.entries.some(entry => entry.name === targetName)) {

                const overwrite = await openDialog({
                    eyebrow: "UPLOAD",
                    title: "Replace existing file?",
                    danger: true,
                    confirmLabel: "Replace",
                    message: `
                        <p>
                            <strong>${escapeHtml(targetName)}</strong>
                            already exists in this folder and will be
                            overwritten.
                        </p>
                    `
                });

                if (!overwrite) {
                    continue;
                }
            }

            toast(
                "Uploading",
                `${targetName} (${formatBytes(file.size)})`
            );

            await apiUpload(
                serverApi(
                    name,
                    `/upload?path=${encodeURIComponent(
                        fmJoin(state.fm.path, targetName)
                    )}`
                ),
                file
            );

            uploaded += 1;

        } catch (error) {

            toast("Upload failed", error.message, "error");
        }
    }

    if (uploaded) {
        toast("Upload complete", `${uploaded} file(s) uploaded.`);
    }

    fmLoad(name, state.fm.path);
}


/* ------------------------------------------------------------
   Backups
   ------------------------------------------------------------ */

function backupRowHtml(backup, options = {}) {

    const server = options.server;

    const id = escapeHtml(backup.id);
    const serverName = escapeHtml(backup.server || "");

    return `
        <div class="bk-row">

            <div class="bk-main">
                <strong>${escapeHtml(formatDateTime(backup.created_at))}</strong>
                <small>
                    ${options.showServer ? `${serverName} • ` : ""}${escapeHtml(backup.id)}
                    ${backup.description
                        ? ` • ${escapeHtml(backup.description)}`
                        : ""}
                </small>
            </div>

            <span class="bk-size">
                ${escapeHtml(formatBytes(backup.size_bytes))}
                ${backup.file_count !== null && backup.file_count !== undefined
                    ? `<small>${escapeHtml(backup.file_count)} files</small>`
                    : ""}
            </span>

            <span class="bk-actions">
                ${options.global ? (
                    options.serverExists
                        ? `<button class="secondary-button" type="button"
                               data-bk-open-server="${serverName}">
                               Open server
                           </button>`
                        : `<span class="muted">Server deleted</span>`
                ) : `
                    <button class="secondary-button" type="button"
                        data-bk-action="restore"
                        data-bk-id="${id}"
                        data-bk-server="${serverName}"
                        ${serverIsBusy(server) ? "disabled" : ""}
                        title="${serverIsBusy(server)
                            ? "Stop the server before restoring"
                            : "Restore this backup"}">
                        Restore
                    </button>
                `}

                <button class="danger-button" type="button"
                    data-bk-action="delete"
                    data-bk-id="${id}"
                    data-bk-server="${serverName}">
                    Delete
                </button>
            </span>

        </div>
    `;
}


function renderBackupsTab(server) {

    const container = $("server-detail-tab-content");

    if (!container) {
        return;
    }

    container.innerHTML = `
        <div class="detail-panel" id="bk-root"
            data-bk-server-name="${escapeHtml(server.name)}">

            <h3>Server Backups</h3>

            <p class="detail-panel-description">
                Backups are saved to your chosen backup drive (see the Backups page); folder name in
                backups/${escapeHtml(server.name)}. Automatic scheduled
                backups are not available yet — create them manually
                for now.
            </p>

            <div class="bk-toolbar">

                <div class="bk-summary" id="bk-summary"></div>

                <div class="fm-actions">
                    <button class="primary-button" type="button"
                        data-bk-action="create">◈ Create Backup</button>
                    <button class="icon-button" type="button"
                        data-bk-action="refresh" title="Refresh"
                        aria-label="Refresh">↻</button>
                </div>

            </div>

            <div id="bk-list" class="bk-list">
                ${emptyStateHtml("Loading backups…", "")}
            </div>

        </div>
    `;

    loadServerBackups(server.name);
}


async function loadServerBackups(name) {

    const list = $("bk-list");

    if (!list) {
        return;
    }

    try {

        const backups = await apiGet(serverApi(name, "/backups"));

        if (!$("bk-list")) {
            return;
        }

        const items = Array.isArray(backups) ? backups : [];

        const server = findServer(name);

        const total = items.reduce(
            (sum, item) => sum + numberValue(item.size_bytes),
            0
        );

        $("bk-summary").textContent = items.length
            ? `${items.length} backup${items.length === 1 ? "" : "s"} • ${formatBytes(total)}`
            : "";

        list.innerHTML = items.length
            ? items.map(
                item => backupRowHtml(item, { server })
            ).join("")
            : emptyStateHtml(
                "No backups yet",
                "Create a backup to protect this server's world and settings."
            );

    } catch (error) {

        if ($("bk-list")) {
            list.innerHTML = emptyStateHtml(
                "Unable to load backups",
                error.message
            );
        }
    }
}


async function backupCreateFlow(name) {

    const server = findServer(name);
    const running = serverIsRunning(server);

    const fields = [{
        name: "description",
        label: "Description (optional)",
        placeholder: "Before installing plugins"
    }];

    if (running) {

        fields.push({
            name: "stop_running",
            type: "checkbox",
            label: "Stop the server first (safest — recommended)",
            value: false
        });
    }

    const created = await openDialog({
        eyebrow: "BACKUPS",
        title: "Create backup",
        confirmLabel: "Create Backup",
        busyLabel: "Creating backup… this can take a while",
        fields,
        message: running
            ? `<p>
                   This server is running. HostStick asks Minecraft to
                   save first, but files can still change while they are
                   being copied. Stopping the server first gives a fully
                   consistent backup.
               </p>`
            : "<p>This copies the server's files into a new backup.</p>",
        submit: async values => {

            await apiPost(
                serverApi(name, "/backups"),
                {
                    description: values.description || "",
                    stop_running: Boolean(values.stop_running)
                }
            );
        }
    });

    if (!created) {
        return;
    }

    toast("Backup created", name);

    if (created.stop_running) {
        await loadServers();
    }

    if ($("bk-list")) {
        loadServerBackups(name);
    }
}


async function backupRestoreFlow(name, id) {

    const server = findServer(name);

    if (serverIsBusy(server)) {

        toast(
            "Cannot restore",
            "Stop the server before restoring a backup.",
            "error"
        );

        return;
    }

    const restored = await openDialog({
        eyebrow: "BACKUPS",
        title: "Restore backup?",
        danger: true,
        confirmLabel: "Restore Backup",
        busyLabel: "Restoring… this can take a while",
        message: `
            <p>
                This replaces <strong>all current files</strong> of
                <strong>${escapeHtml(name)}</strong> with the contents of
                backup <strong>${escapeHtml(id)}</strong>.
            </p>
            <p>
                Anything changed or created since that backup — worlds,
                settings, uploads — will be lost. Consider creating a
                fresh backup of the current state first.
            </p>
        `,
        submit: async () => {
            await apiPost(
                serverApi(name, "/restore"),
                { backup_id: id }
            );
        }
    });

    if (!restored) {
        return;
    }

    toast("Backup restored", `${name} was restored from ${id}.`);

    state.fm = {
        server: null, path: "", entries: [],
        loading: false, error: "", editor: null
    };

    await loadServers();
}


async function backupDeleteFlow(name, id) {

    const deleted = await openDialog({
        eyebrow: "BACKUPS",
        title: "Delete backup?",
        danger: true,
        confirmLabel: "Delete Backup",
        busyLabel: "Deleting…",
        message: `
            <p>
                Backup <strong>${escapeHtml(id)}</strong> will be
                permanently deleted. This cannot be undone.
            </p>
        `,
        submit: async () => {
            await apiDelete(
                serverApi(name, `/backups/${encodeURIComponent(id)}`)
            );
        }
    });

    if (!deleted) {
        return;
    }

    toast("Backup deleted", id);

    if ($("bk-list")) {
        loadServerBackups(name);
    }

    if ($("backups-overview")) {
        renderBackupsPage();
    }
}


async function renderBackupsPage() {

    const container = $("backups-overview");

    if (!container) {
        return;
    }

    try {

        const backups = await apiGet("/api/backups");

        const items = Array.isArray(backups) ? backups : [];

        const total = items.reduce(
            (sum, item) => sum + numberValue(item.size_bytes),
            0
        );

        const names = new Set(state.servers.map(server => server.name));

        container.innerHTML = `
            <div class="card-heading">
                <div>
                    <span class="eyebrow">ALL SERVERS</span>
                    <h3>Existing Backups</h3>
                </div>
                <span class="status-pill neutral">
                    ${items.length} • ${escapeHtml(formatBytes(total))}
                </span>
            </div>

            <div class="bk-list">
                ${items.length
                    ? items.map(item => backupRowHtml(item, {
                        global: true,
                        showServer: true,
                        serverExists: names.has(item.server)
                    })).join("")
                    : emptyStateHtml(
                        "No backups yet",
                        "Open a server and use its Backups tab to create one."
                    )}
            </div>
        `;

    } catch (error) {

        container.innerHTML = emptyStateHtml(
            "Unable to load backups",
            error.message
        );
    }
}


/* ------------------------------------------------------------
   Event wiring for the new features
   ------------------------------------------------------------ */

document.addEventListener("click", event => {

    const target = event.target;

    /* Port notice dismiss */

    const dismiss = target.closest("[data-dismiss-port-notice]");

    if (dismiss) {

        delete state.portNotices[dismiss.dataset.dismissPortNotice];

        document.querySelector(".notice-warning[data-port-notice]")?.remove();

        if (state.currentServer) {
            renderServerDetail(state.currentServer);
        }

        return;
    }

    /* Delete server */

    const del = target.closest("[data-delete-server]");

    if (del) {
        deleteServerFlow(del.dataset.deleteServer);
        return;
    }

    /* Players refresh */

    if (target.closest("[data-players-refresh]") && state.currentServer) {
        loadPlayers(state.currentServer);
        return;
    }

    /* File manager */

    const nav = target.closest("[data-fm-nav]");

    if (nav) {
        fmNavigate(nav.dataset.fmNav);
        return;
    }

    const open = target.closest("[data-fm-open]");

    if (open) {

        if (open.dataset.fmKind === "directory") {
            fmNavigate(open.dataset.fmOpen);
        } else {
            fmOpenFile(
                open.dataset.fmOpen,
                numberValue(open.dataset.fmSize)
            );
        }

        return;
    }

    const fmButton = target.closest("[data-fm-action]");

    if (fmButton) {

        fmAction(
            fmButton.dataset.fmAction,
            fmButton.dataset.fmTarget || "",
            fmButton.dataset.fmKind || ""
        );

        return;
    }

    /* Backups */

    const openServer = target.closest("[data-bk-open-server]");

    if (openServer) {

        state.currentServerTab = "backups";

        navigate(`/servers/${encodeURIComponent(openServer.dataset.bkOpenServer)}`);

        return;
    }

    const bk = target.closest("[data-bk-action]");

    if (bk) {

        const root = $("bk-root");

        const serverName = bk.dataset.bkServer
            || root?.dataset.bkServerName
            || state.currentServer;

        const action = bk.dataset.bkAction;

        if (action === "create") {
            backupCreateFlow(serverName);
        } else if (action === "refresh") {
            loadServerBackups(serverName);
        } else if (action === "restore") {
            backupRestoreFlow(serverName, bk.dataset.bkId);
        } else if (action === "delete") {
            backupDeleteFlow(serverName, bk.dataset.bkId);
        }
    }
});


document.addEventListener("change", event => {

    if (event.target.id === "fm-upload-input") {

        fmUploadFiles(event.target.files);

        event.target.value = "";
    }
});


/* Warn before leaving an unsaved file edit */

document.addEventListener("click", async event => {

    if (!fmEditorDirty()) {
        return;
    }

    const leaving = event.target.closest(
        "[data-server-tab], a[href]:not([download])"
    );

    if (!leaving || leaving.dataset.discardConfirmed) {
        return;
    }

    event.preventDefault();
    event.stopPropagation();

    const discard = await openDialog({
        eyebrow: "UNSAVED CHANGES",
        title: "Discard changes?",
        danger: true,
        confirmLabel: "Discard",
        message: "<p>You have unsaved changes in the file editor.</p>"
    });

    if (!discard) {
        return;
    }

    state.fm.editor = null;

    leaving.click();

}, true);


window.addEventListener("beforeunload", event => {

    if (fmEditorDirty()) {
        event.preventDefault();
        event.returnValue = "";
    }
});



/* ============================================================
   HostStick UI EXTENSIONS
   Memory inputs, create-server options, Minecraft configuration,
   player management, schedule page, storage devices, small UI fixes.
   ============================================================ */

STATEFUL_DETAIL_TABS.add("configuration");
STATEFUL_DETAIL_TABS.add("players");

function isMinecraft(server) {
    return (server.type || server.server_type) === "minecraft";
}

function errText(error) {
    return (error && error.message) ? error.message : String(error);
}

/* ---------- memory presets (1/2/4/8 GB buttons) ---------- */

function memPresetsHtml(targetId) {
    return [1, 2, 4, 8].map(function (g) {
        return '<button type="button" class="mem-preset" data-mem-target="' + targetId +
            '" data-mb="' + (g * 1024) + '">' + g + ' GB</button>';
    }).join("");
}

function memToMb(value) {
    const m = String(value || "").trim().match(/^(\d+(?:\.\d+)?)\s*(k|kb|m|mb|g|gb)?$/i);
    if (!m) { return 0; }
    const n = parseFloat(m[1]);
    const u = (m[2] || "m").toLowerCase()[0];
    return Math.round(u === "g" ? n * 1024 : (u === "k" ? n / 1024 : n));
}

document.addEventListener("click", function (event) {
    const button = event.target.closest(".mem-preset");
    if (!button) { return; }
    const input = $(button.dataset.memTarget);
    if (input) { input.value = button.dataset.mb; }
});

(function fillCreatePresets() {
    const a = $("create-min-presets");
    const b = $("create-max-presets");
    if (a) { a.innerHTML = memPresetsHtml("create-memory-min"); }
    if (b) { b.innerHTML = memPresetsHtml("create-memory-max"); }
})();

/* ---------- New Server button only on Dashboard / Servers ---------- */

function updateNewServerButton() {
    const route = parseRoute();
    const button = $("quick-create");
    if (!button) { return; }
    const show = route.server === null && (route.page === "/" || route.page === "/servers");
    button.classList.toggle("sb-hidden", !show);
}

// Register the backup-drive handler once, not every time the route renders.
document.addEventListener("click", async function (event) {
    const button = event.target.closest("[data-backup-dest]");
    if (!button || button.disabled) { return; }

    button.disabled = true;
    try {
        const result = await apiPost(
            "/api/storage/backup-destination",
            { mount: button.dataset.backupDest }
        );
        toast("Backup drive changed", "New backups go to " + result.path);
    } catch (error) {
        toast("Could not use that drive", errText(error), "error");
    } finally {
        loadBackupDestinations();
    }
});

const _renderRouteOriginal = renderRoute;
renderRoute = function () {
    _renderRouteOriginal();
    updateNewServerButton();

    if (parseRoute().page === "/schedule" && parseRoute().server === null) {
        renderSchedulePage();
    }
};

/* ---------- whole server card opens the server ---------- */

document.addEventListener("click", function (event) {
    const card = event.target.closest(".server-card");
    if (!card) { return; }
    if (event.target.closest("a, button, [data-action]")) { return; }
    const link = card.querySelector("a.open-action");
    if (link) { navigate(link.getAttribute("href")); }
});

/* ---------- Configuration tab (Minecraft) ---------- */

const _renderServerTabOriginal = renderServerTab;
renderServerTab = function (server, tab) {
    if (tab === "configuration" && isMinecraft(server)) {
        renderConfigTab(server);
        return;
    }
    if (tab === "players" && isMinecraft(server)) {
        renderPlayersTab(server);
        return;
    }
    _renderServerTabOriginal(server, tab);
};

function cfgFieldHtml(field) {
    const key = escapeHtml(field.key);
    const label = escapeHtml(field.label);
    const desc = field.description ? '<small>' + escapeHtml(field.description) + '</small>' : "";
    const orig = escapeHtml(String(field.value));

    if (field.type === "bool") {
        return '<label class="form-check cfg-check"><input type="checkbox" data-setting-key="' + key +
            '" data-orig="' + (field.value ? "true" : "false") + '"' + (field.value ? " checked" : "") +
            '><span><strong>' + label + '</strong>' + desc + '</span></label>';
    }

    if (field.type === "choice") {
        const options = field.choices.map(function (choice) {
            return '<option value="' + escapeHtml(choice) + '"' + (choice === field.value ? " selected" : "") +
                '>' + escapeHtml(choice.charAt(0).toUpperCase() + choice.slice(1)) + '</option>';
        }).join("");
        return '<label class="form-field"><span>' + label + '</span><select data-setting-key="' + key +
            '" data-orig="' + orig + '">' + options + '</select>' + desc + '</label>';
    }

    if (field.type === "int") {
        const unit = field.unit ? " (" + escapeHtml(field.unit) + ")" : "";
        return '<label class="form-field"><span>' + label + unit + '</span><input type="number" data-setting-key="' + key +
            '" data-orig="' + orig + '" value="' + orig + '" min="' + field.min + '" max="' + field.max + '">' + desc + '</label>';
    }

    const genNote = field.generated
        ? '<small class="cfg-note">Auto-generated — this is the seed Minecraft picked for this world.</small>'
        : "";

    if (field.key === "seed") {
        // Hidden by default; the button reveals it on demand.
        return '<label class="form-field"><span>' + label + '</span>' +
            '<span class="seed-field"><input type="password" data-pw-toggle="1" maxlength="200" data-setting-key="' + key +
            '" data-orig="' + orig + '" value="' + orig + '" autocomplete="off">' +
            '<button type="button" class="seed-toggle" data-seed-toggle>Show</button></span>' +
            desc + genNote + '</label>';
    }

    return '<label class="form-field"><span>' + label + '</span><input type="text" maxlength="200" data-setting-key="' + key +
        '" data-orig="' + orig + '" value="' + orig + '">' + desc + genNote + '</label>';
}

async function renderConfigTab(server) {
    const container = $("server-detail-tab-content");
    if (!container) { return; }

    if (serverTypeOf(server) !== "minecraft") {
        return renderTypeConfigTab(server);
    }

    container.innerHTML = '<div class="detail-panel">' + emptyStateHtml("Loading settings…", "") + '</div>';

    let data;
    try {
        data = await apiGet(serverApi(server.name, "/settings"));
    } catch (error) {
        if ($("server-detail-tab-content") && state.currentServerTab === "configuration") {
            $("server-detail-tab-content").innerHTML =
                '<div class="detail-panel">' + emptyStateHtml("Unable to load settings", errText(error)) + '</div>';
        }
        return;
    }

    const target = $("server-detail-tab-content");
    if (!target || state.currentServerTab !== "configuration" || state.currentServer !== server.name) { return; }

    const groups = [];
    const byGroup = {};
    data.fields.forEach(function (field) {
        const g = field.group || "Other";
        if (!byGroup[g]) { byGroup[g] = []; groups.push(g); }
        byGroup[g].push(field);
    });

    const general = data.general;

    let html = '<div class="detail-panel cfg-panel">' +
        '<div class="cfg-top"><div><h3>Configuration</h3>' +
        '<p class="detail-panel-description">Minecraft ' + escapeHtml(data.version) + ' · ' +
        (data.running
            ? 'Server is running: game rules, difficulty and whitelist apply instantly, everything else after a restart.'
            : 'Server is stopped: changes apply the next time it starts.') +
        '</p></div><button class="primary-button" type="button" data-cfg-save>Save changes</button></div>';

    html += '<div class="cfg-section" id="cfg-sec-resources"><h4>Resources</h4><div class="cfg-grid">' +
        '<label class="form-field"><span>Minimum memory (MB)</span><input type="number" id="cfg-mem-min" min="128" step="128" value="' +
        general.memory_min_mb + '" data-orig="' + general.memory_min_mb + '"><div class="mem-presets">' + memPresetsHtml("cfg-mem-min") + '</div></label>' +
        '<label class="form-field"><span>Maximum memory (MB)</span><input type="number" id="cfg-mem-max" min="128" step="128" value="' +
        general.memory_max_mb + '" data-orig="' + general.memory_max_mb + '"><div class="mem-presets">' + memPresetsHtml("cfg-mem-max") + '</div></label>' +
        '</div><label class="form-check cfg-check"><input type="checkbox" id="cfg-include" data-orig="' +
        (general.include_in_restart ? "true" : "false") + '"' + (general.include_in_restart ? " checked" : "") +
        '><span><strong>Include in scheduled restart group</strong><small>Restarted by the scheduled restart group task on the Schedule page.</small></span></label></div>';

    groups.forEach(function (group) {
        // Text inputs / dropdowns first, checkboxes last, so a section reads tidily.
        const sectionFields = byGroup[group].slice().sort(function (a, b) {
            return (a.type === "bool" ? 1 : 0) - (b.type === "bool" ? 1 : 0);
        });
        const groupId = "cfg-sec-" + String(group).toLowerCase()
            .replace(/[^a-z0-9]+/g, "-")
            .replace(/^-+|-+$/g, "");

        html += '<div class="cfg-section" id="' + groupId + '"><h4>' + escapeHtml(group) + '</h4><div class="cfg-grid">' +
            sectionFields.map(cfgFieldHtml).join("") + '</div></div>';
    });

    html += '<div class="cfg-section" id="cfg-sec-icon"><h4>Server icon</h4>' +
        '<p class="detail-panel-description">Shown next to the server in the Minecraft multiplayer list. Cropped to a square and saved as a 64\u00d764 PNG (<code>server-icon.png</code>) in the server folder.</p>' +
        '<div class="icon-editor">' +
        '<div class="icon-preview" id="server-icon-preview"><div class="server-icon-placeholder">?</div></div>' +
        '<div class="icon-editor-actions">' +
        '<button class="secondary-button" type="button" id="icon-upload-btn">Upload image\u2026</button>' +
        '<button class="secondary-button" type="button" id="icon-remove-btn" hidden>Remove</button>' +
        '<span class="muted" id="icon-hint">PNG, JPG, WebP or GIF \u2014 you can pan and zoom.</span>' +
        '</div>' +
        '<input type="file" id="icon-file-input" accept="image/png,image/jpeg,image/webp,image/gif" hidden>' +
        '</div></div>';

    html += '<div class="cfg-section" id="cfg-sec-access"><h4>Access</h4>' +
        '<label class="toggle-control secure-toggle">' +
        '<input type="checkbox" id="cfg-secure" data-secure-toggle' + (server.secure_access ? " checked" : "") + '>' +
        '<span class="toggle-slider"></span>' +
        '<span class="toggle-text"><strong>Secure access</strong>' +
        '<small id="cfg-secure-hint">' + (server.secure_access
            ? "On \u2014 this server listens on localhost only (reachable by the host and the relay tunnel)."
            : "Off \u2014 this server is reachable directly on your LAN.") + '</small></span>' +
        '</label>' +
        '<p class="detail-panel-description" id="cfg-secure-note">Restart the server for a change to take effect.</p></div>';

    html += '</div>';

    target.innerHTML = html;

    loadServerIcon(server.name);
}


document.addEventListener("change", async function (event) {
    const input = event.target.closest("[data-secure-toggle]");
    if (!input) { return; }

    const name = state.currentServer;
    if (!name) { return; }

    const enabled = !!input.checked;
    input.disabled = true;

    try {
        const result = await apiPost(serverApi(name, "/secure-access"), { enabled: enabled });

        const server = findServer(name);
        if (server) {
            server.secure_access = !!(result && typeof result.secure_access === "boolean"
                ? result.secure_access
                : enabled);
        }

        // Update the description in place. This is the whole point of the
        // fix: no page reload and no tab re-render, so every other unsaved
        // field on the Configuration form is left exactly as the user left it.
        const hint = $("cfg-secure-hint");
        if (hint) {
            hint.textContent = enabled
                ? "On \u2014 this server listens on localhost only (reachable by the host and the relay tunnel)."
                : "Off \u2014 this server is reachable directly on your LAN.";
        }

        toast("Secure access", enabled
            ? "Enabled. Restart the server to apply."
            : "Disabled. Restart the server to apply.");
    } catch (error) {
        input.checked = !enabled;
        toast("Secure access", errText(error), "error");
    } finally {
        input.disabled = false;
    }
});


async function cfgSave(button) {
    const name = state.currentServer;
    if (!name) { return; }

    const values = {};
    document.querySelectorAll("[data-setting-key]").forEach(function (el) {
        const current = el.type === "checkbox" ? String(el.checked) : String(el.value);
        if (current !== el.dataset.orig) {
            values[el.dataset.settingKey] = el.type === "checkbox" ? el.checked : el.value;
        }
    });

    const general = {};
    const minEl = $("cfg-mem-min");
    const maxEl = $("cfg-mem-max");
    const incl = $("cfg-include");

    if (minEl && maxEl && (minEl.value !== minEl.dataset.orig || maxEl.value !== maxEl.dataset.orig)) {
        general.memory_min_mb = minEl.value;
        general.memory_max_mb = maxEl.value;
    }
    if (incl && String(incl.checked) !== incl.dataset.orig) {
        general.include_in_restart = incl.checked;
    }

    if (!Object.keys(values).length && !Object.keys(general).length) {
        toast("Nothing to save", "No settings were changed.");
        return;
    }

    button.disabled = true;
    try {
        const result = await apiPost(serverApi(name, "/settings"), { values: values, general: general });
        toast("Settings saved", name);
        if (result.restart_required && result.restart_required.length) {
            toast("Restart needed", "Applies after a restart: " + result.restart_required.join(", "), "warning");
        }
        await loadServers();
        const server = findServer(name);
        if (server && state.currentServerTab === "configuration") { renderConfigTab(server); }
    } catch (error) {
        toast("Could not save settings", errText(error), "error");
    } finally {
        button.disabled = false;
    }
}

document.addEventListener("click", function (event) {
    const save = event.target.closest("[data-cfg-save]");
    if (save) { cfgSave(save); }
});

/* ---------- Players tab: whitelist / operators / bans ---------- */

function renderPlayersTab(server) {
    const container = $("server-detail-tab-content");
    if (!container) { return; }
    container.innerHTML =
        '<div class="detail-panel"><div class="players-header"><div><h3>Online players</h3>' +
        '<p class="detail-panel-description">Live player information from the Minecraft management interface.</p></div>' +
        '<button class="secondary-button" type="button" data-players-refresh>↻ Refresh</button></div>' +
        '<div id="server-players"></div></div>' +
        '<div id="pm-root" class="pm-root"></div>';
    loadPlayers(server.name);
    pmLoad(server.name);
}

async function pmLoad(name) {
    const root = $("pm-root");
    if (!root) { return; }
    root.innerHTML = emptyStateHtml("Loading player lists…", "");
    try {
        pmRender(await apiGet(serverApi(name, "/player-lists")));
    } catch (error) {
        if ($("pm-root")) { $("pm-root").innerHTML = emptyStateHtml("Unable to load player lists", errText(error)); }
    }
}

function pmBox(inner) {
    return '<div class="pm-box detail-panel">' + inner + '</div>';
}

function pmSection(title, description, addHtml, rowsHtml, count) {
    return '<div class="pm-section"><div class="pm-head"><h4>' + title + ' <span class="muted">(' + count + ')</span></h4><p>' +
        description + '</p></div>' + addHtml + '<div class="pm-list">' +
        (rowsHtml || '<div class="pm-empty">Nobody yet.</div>') + '</div></div>';
}

function pmAddForm(action, field, placeholder, extra) {
    return '<form class="pm-form pm-add" data-pm-action="' + action + '"><input type="text" name="' + field +
        '" placeholder="' + placeholder + '" autocomplete="off" required' + (field === "player" ? ' list="pm-known"' : '') + '>' +
        (extra || "") + '<button class="primary-button" type="submit">Add</button></form>';
}

function pmRow(main, sub, label, action, attr, value) {
    return '<div class="pm-row"><div class="pm-main"><strong>' + escapeHtml(main) + '</strong>' +
        (sub ? '<small>' + escapeHtml(sub) + '</small>' : '') + '</div><button class="secondary-button" type="button" data-pm-action="' +
        action + '" data-pm-' + attr + '="' + escapeHtml(value) + '">' + label + '</button></div>';
}

function pmRender(data) {
    const root = $("pm-root");
    if (!root) { return; }

    const reason = '<input type="text" name="reason" placeholder="Reason (optional)" maxlength="200">';
    const levels = '<select name="level"><option value="">Default (level ' + data.default_op_level + ')</option>' +
        '<option value="1">Level 1 – bypass spawn protection</option><option value="2">Level 2 – gamemode, give, etc.</option>' +
        '<option value="3">Level 3 – kick, ban, op</option><option value="4">Level 4 – everything</option></select>';

    let html = '<div class="pm-intro"><h3>Player lists</h3><p class="detail-panel-description">' +
        (data.running
            ? 'Changes are sent to the running server.'
            : 'The server is stopped, so changes are written straight to its files' +
              (data.online_mode ? ' (adding a new name needs this computer to be online to look up the player).' : '.')) +
        '</p>' +
        '<label class="form-check cfg-check"><input type="checkbox" data-pm-wl' + (data.whitelist_enabled ? " checked" : "") +
        '><span><strong>Whitelist enabled</strong><small>Only players on the whitelist can join.</small></span></label>' +
        '</div>';

    html += '<datalist id="pm-known">' + data.known.map(function (p) {
        return '<option value="' + escapeHtml(p.name) + '"></option>';
    }).join("") + '</datalist>';

    html += pmBox(pmSection("Whitelist", "Players allowed to join when the whitelist is on.",
        pmAddForm("whitelist_add", "player", "Player name"),
        data.whitelist.map(function (p) { return pmRow(p.name, p.uuid, "Remove", "whitelist_remove", "player", p.name); }).join(""),
        data.whitelist.length));

    html += pmBox(pmSection("Operators", "Players who can run admin commands.",
        pmAddForm("op", "player", "Player name", levels),
        data.ops.map(function (p) { return pmRow(p.name, "Level " + p.level, "Remove", "deop", "player", p.name); }).join(""),
        data.ops.length));

    html += pmBox(
        pmSection("Banned players", "Players who cannot join.",
            pmAddForm("ban", "player", "Player name", reason),
            data.banned.map(function (p) {
                return pmRow(p.name, p.reason || "No reason given", "Unban", "pardon", "player", p.name);
            }).join(""),
            data.banned.length) +
        pmSection("Banned IP addresses", "Addresses that cannot connect.",
            pmAddForm("ban_ip", "ip", "IP address", reason),
            data.banned_ips.map(function (p) {
                return pmRow(p.ip, p.reason || "No reason given", "Unban", "pardon_ip", "ip", p.ip);
            }).join(""),
            data.banned_ips.length)
    );

    root.innerHTML = html;
}

async function pmAct(action, payload) {
    const name = state.currentServer;
    if (!name) { return false; }
    try {
        const body = Object.assign({ action: action }, payload);
        const result = await apiPost(serverApi(name, "/player-action"), body);
        toast("Players", result.message || "Done.");
        pmRender(result);
        return true;
    } catch (error) {
        toast("Player action failed", errText(error), "error");
        if ($("pm-root")) { pmLoad(name); }
        return false;
    }
}

document.addEventListener("click", function (event) {
    const button = event.target.closest("button[data-pm-action]");
    if (!button) { return; }
    const payload = {};
    if (button.dataset.pmPlayer) { payload.player = button.dataset.pmPlayer; }
    if (button.dataset.pmIp) { payload.ip = button.dataset.pmIp; }
    pmAct(button.dataset.pmAction, payload);
});

document.addEventListener("submit", async function (event) {
    const form = event.target.closest("form.pm-form");
    if (!form) { return; }
    event.preventDefault();
    const payload = {};
    new FormData(form).forEach(function (value, key) { payload[key] = value; });
    if (await pmAct(form.dataset.pmAction, payload)) { form.reset(); }
});

document.addEventListener("change", function (event) {
    if (event.target.matches("[data-pm-wl]")) {
        pmAct("whitelist_enabled", { enabled: event.target.checked });
    }
});

/* ---------- Backups page: real storage devices ---------- */

function storageIcon(device) {
    return device.kind === "usb" ? "USB" : "PC";
}

async function loadBackupDestinations() {
    const card = document.querySelector("#page-backups .backup-storage-section .panel-card");
    if (!card) { return; }

    let devices;
    try {
        devices = await apiGet("/api/storage");
    } catch (error) {
        return;
    }

    if (!Array.isArray(devices)) { devices = []; }

    card.querySelectorAll(".destination-row").forEach(function (row) { row.remove(); });
    const pill = card.querySelector("#backup-dest-count");
    if (pill) { pill.textContent = devices.length + " DETECTED"; }

    devices.forEach(function (device) {
        const details = [device.model, device.kind_label, device.filesystem, device.mount]
            .filter(Boolean).join(" • ");
        const space = formatBytes(device.free_bytes) + " free of " + formatBytes(device.total_bytes);
        const row = document.createElement("div");
        row.className = "destination-row";
        row.innerHTML = '<div class="destination-icon">' + storageIcon(device) + '</div><div class="destination-info"><strong>' +
            escapeHtml(device.name) + '</strong><span>' + escapeHtml(details) + '</span><span>' + escapeHtml(space) + '</span></div>' +
            (device.is_backup_destination ? '<span class="status-pill">BACKUPS GO HERE</span>' : '<button class="secondary-button" type="button" data-backup-dest="' + escapeHtml(device.mount) + '">Use for backups</button>');
        card.appendChild(row);
    });
}

const _renderBackupsPageOriginal = renderBackupsPage;
renderBackupsPage = async function () {
    await _renderBackupsPageOriginal();
    loadBackupDestinations();
};

/* ---------- Schedule page ---------- */

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const ACTION_LABELS = { restart: "Restart", stop: "Stop", start: "Start", backup: "Back up", command: "Run command" };
const SCH = { data: null };

function fmtIso(iso) {
    if (!iso) { return "—"; }
    const d = new Date(iso);
    if (isNaN(d.getTime())) { return String(iso); }
    return d.toLocaleString([], { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

function daysText(days) {
    if (!days || days.length === 7) { return "Every day"; }
    return days.map(function (d) { return DAY_NAMES[d]; }).join(", ");
}

function scopeText(task) {
    if (task.scope === "all") { return "All servers"; }
    const names = (task.targets || []);
    const label = task.scope === "selected" ? "Servers" : "Included servers";
    return label + ": " + (names.length ? names.join(", ") : "none");
}

async function renderSchedulePage() {
    const container = $("schedule-content");
    if (!container) { return; }

    let data;
    try {
        data = await apiGet("/api/schedules");
    } catch (error) {
        container.innerHTML = emptyStateHtml("Unable to load schedule", errText(error));
        return;
    }
    SCH.data = data;

    const mc = state.servers.filter(isMinecraft);

    let html = '<article class="panel-card sch-card"><div class="card-heading"><div><span class="eyebrow">RESTART GROUP</span>' +
        '<h3>Servers included in scheduled restarts</h3></div></div>';

    if (!mc.length) {
        html += '<p class="muted">No Minecraft servers yet.</p>';
    } else {
        html += '<div class="sch-servers">' + mc.map(function (server) {
            return '<label class="form-check"><input type="checkbox" data-sch-include="' + escapeHtml(server.name) + '"' +
                (server.include_in_restart ? " checked" : "") + '><span>' + escapeHtml(server.name) + '</span></label>';
        }).join("") + '</div>';
    }
    html += '</article>';

    html += '<div class="section-heading section-heading-spaced"><div><span class="eyebrow">TASKS</span><h3>Scheduled tasks</h3></div>' +
        '<span class="muted">Times are ' + escapeHtml(data.timezone || "local") + ' · tasks only run while HostStick is running</span></div>';

    html += '<div class="sch-list">' + data.tasks.map(function (task) {
        return '<article class="panel-card sch-task"><div class="sch-main"><div class="sch-title"><strong>' + escapeHtml(task.name) +
            '</strong><span class="status-pill neutral">' + escapeHtml(ACTION_LABELS[task.action] || task.action) + '</span>' +
            (task.running ? '<span class="status-pill">RUNNING</span>' : '') + '</div>' +
            '<small>' + (task.trigger === "startup" ? "When HostStick starts" : "At " + escapeHtml(task.time) + " · " + escapeHtml(daysText(task.days))) + ' · ' + escapeHtml(scopeText(task)) + '</small>' +
            (task.action === "command" ? '<small><code>' + escapeHtml(task.command) + '</code></small>' : '') +
            '<small>Next run: ' + escapeHtml(task.enabled ? fmtIso(task.next_run) : "disabled") +
            ' · Last run: ' + escapeHtml(task.last_run || "never") + '</small></div>' +
            '<div class="sch-actions"><label class="toggle-control"><input type="checkbox" data-sch-toggle="' + escapeHtml(task.id) + '"' +
            (task.enabled ? " checked" : "") + '><span class="toggle-slider"></span><span>On</span></label>' +
            '<button class="secondary-button" type="button" data-sch-run="' + escapeHtml(task.id) + '">Run now</button>' +
            '<button class="secondary-button" type="button" data-sch-edit="' + escapeHtml(task.id) + '">Edit</button>' +
            (task.builtin ? '' : '<button class="danger-button" type="button" data-sch-delete="' + escapeHtml(task.id) + '">Delete</button>') +
            '</div></article>';
    }).join("") + '</div>';

    html += '<div class="section-heading section-heading-spaced"><div><span class="eyebrow">HISTORY</span><h3>Recent runs</h3></div></div>';

    if (!data.history.length) {
        html += '<p class="muted">Nothing has run yet.</p>';
    } else {
        html += '<article class="panel-card"><div class="bk-list">' + data.history.slice(0, 12).map(function (entry) {
            const summary = entry.results.map(function (r) { return r.server + ": " + r.message; }).join(" · ");
            return '<div class="sch-hist"><strong>' + escapeHtml(entry.task) + '</strong> <span class="muted">' +
                escapeHtml(fmtIso(entry.time)) + ' · ' + escapeHtml(entry.trigger) + (entry.ok ? '' : ' · had errors') +
                '</span><small>' + escapeHtml(summary) + '</small></div>';
        }).join("") + '</div></article>';
    }

    container.innerHTML = html;
}

function openTaskEditor(task) {
    return new Promise(function (resolve) {
        const isNew = !task;
        const t = Object.assign({
            name: "", enabled: true, action: "restart", scope: "included", servers: [],
            trigger: "time", time: "03:00", days: [0, 1, 2, 3, 4, 5, 6], command: "", warn_seconds: 30
        }, task || {});
        const suggestions = (SCH.data && SCH.data.suggestions) || [];

        const backdrop = document.createElement("div");
        backdrop.className = "modal-backdrop";

        const actionOptions = Object.keys(ACTION_LABELS).map(function (key) {
            return '<option value="' + key + '"' + (t.action === key ? " selected" : "") + '>' + ACTION_LABELS[key] + '</option>';
        }).join("");

        const scopeOptions = [["included", "Servers included in restarts"], ["all", "All servers"], ["selected", "Choose servers…"]]
            .map(function (pair) {
                return '<option value="' + pair[0] + '"' + (t.scope === pair[0] ? " selected" : "") + '>' + pair[1] + '</option>';
            }).join("");

        const serverChecks = state.servers.map(function (server) {
            return '<label class="form-check"><input type="checkbox" name="srv" value="' + escapeHtml(server.name) + '"' +
                (t.servers.indexOf(server.name) >= 0 ? " checked" : "") + '><span>' + escapeHtml(server.name) + '</span></label>';
        }).join("") || '<span class="muted">No servers yet.</span>';

        const dayChecks = DAY_NAMES.map(function (label, index) {
            return '<label class="form-check sch-day"><input type="checkbox" name="day" value="' + index + '"' +
                (t.days.indexOf(index) >= 0 ? " checked" : "") + '><span>' + label + '</span></label>';
        }).join("");

        backdrop.innerHTML = '<form class="modal sb-dialog"><div class="modal-header"><div><span class="eyebrow">SCHEDULE</span><h2>' +
            (isNew ? "New task" : "Edit task") + '</h2></div><button class="icon-button" type="button" data-x-cancel>×</button></div>' +
            '<label class="form-field"><span>Name</span><input type="text" name="name" maxlength="80" required value="' + escapeHtml(t.name) + '"></label>' +
            '<label class="form-field"><span>When</span><select name="trigger"><option value="time"' + (t.trigger !== "startup" ? " selected" : "") + '>At a set time</option><option value="startup"' + (t.trigger === "startup" ? " selected" : "") + '>When HostStick starts</option></select></label>' +
            '<div class="form-row"><label class="form-field"><span>Action</span><select name="action">' + actionOptions + '</select></label>' +
            '<label class="form-field" data-sch-for="time"><span>Time (24-hour)</span><input type="time" name="time" required value="' + escapeHtml(t.time) + '"></label></div>' +
            '<label class="form-field" data-sch-for="command"><span>Console command (no leading /)</span><input type="text" name="command" maxlength="400" value="' +
            escapeHtml(t.command) + '" placeholder="say Hello!"></label>' +
            '<label class="form-field" data-sch-for="warn"><span>Warn players first (seconds)</span><input type="number" name="warn_seconds" min="0" max="600" value="' +
            escapeHtml(t.warn_seconds) + '"></label>' +
            '<label class="form-field"><span>Applies to</span><select name="scope">' + scopeOptions + '</select></label>' +
            '<div data-sch-for="servers" class="sch-servers">' + serverChecks + '</div>' +
            '<div class="form-field" data-sch-for="days"><span>Days</span><div class="sch-days">' + dayChecks + '</div></div>' +
            '<label class="form-check"><input type="checkbox" name="enabled"' + (t.enabled ? " checked" : "") + '><span>Enabled</span></label>' +
            '<div class="form-error hidden"></div>' +
            '<div class="modal-actions"><button class="secondary-button" type="button" data-x-cancel>Cancel</button>' +
            '<button class="primary-button" type="submit">Save</button></div></form>';

        document.body.appendChild(backdrop);
        const form = backdrop.querySelector("form");
        const errorBox = backdrop.querySelector(".form-error");

        function sync() {
            const action = form.elements["action"].value;
            const scope = form.elements["scope"].value;
            backdrop.querySelector('[data-sch-for="command"]').classList.toggle("sb-hidden", action !== "command");
            backdrop.querySelector('[data-sch-for="warn"]').classList.toggle("sb-hidden", action !== "restart" && action !== "stop");
            backdrop.querySelector('[data-sch-for="servers"]').classList.toggle("sb-hidden", scope !== "selected");
            const startup = form.elements["trigger"].value === "startup";
            backdrop.querySelector('[data-sch-for="time"]').classList.toggle("sb-hidden", startup);
            backdrop.querySelector('[data-sch-for="days"]').classList.toggle("sb-hidden", startup);
        }
        sync();
        form.elements["action"].addEventListener("change", sync);
        form.elements["scope"].addEventListener("change", sync);
        form.elements["trigger"].addEventListener("change", sync);

        function close(result) { backdrop.remove(); resolve(result); }

        backdrop.addEventListener("click", function (event) {
            if (event.target.closest("[data-x-cancel]") || event.target === backdrop) { close(false); }
        });

        form.addEventListener("submit", async function (event) {
            event.preventDefault();
            const days = Array.from(form.querySelectorAll('input[name="day"]:checked')).map(function (el) { return parseInt(el.value, 10); });
            const servers = Array.from(form.querySelectorAll('input[name="srv"]:checked')).map(function (el) { return el.value; });
            const payload = {
                name: form.elements["name"].value,
                action: form.elements["action"].value,
                trigger: form.elements["trigger"].value,
                time: form.elements["time"].value,
                command: form.elements["command"].value,
                warn_seconds: form.elements["warn_seconds"].value,
                scope: form.elements["scope"].value,
                servers: servers,
                days: days,
                enabled: form.elements["enabled"].checked
            };
            try {
                if (isNew) {
                    await apiPost("/api/schedules", payload);
                } else {
                    await apiPost("/api/schedules/" + encodeURIComponent(task.id), payload);
                }
                close(true);
            } catch (error) {
                errorBox.textContent = errText(error);
                errorBox.classList.remove("hidden");
            }
        });
    });
}

async function schedulePatch(id, changes) {
    try {
        await apiPost("/api/schedules/" + encodeURIComponent(id), changes);
    } catch (error) {
        toast("Could not update task", errText(error), "error");
    }
    renderSchedulePage();
}

document.addEventListener("click", async function (event) {
    const t = event.target;

    if (t.closest("#schedule-new")) {
        if (!SCH.data) { await renderSchedulePage(); }
        if (await openTaskEditor(null)) { renderSchedulePage(); }
        return;
    }

    const edit = t.closest("[data-sch-edit]");
    if (edit) {
        const task = SCH.data.tasks.find(function (x) { return x.id === edit.dataset.schEdit; });
        if (task && await openTaskEditor(task)) { renderSchedulePage(); }
        return;
    }

    const run = t.closest("[data-sch-run]");
    if (run) {
        try {
            await apiPost("/api/schedules/" + encodeURIComponent(run.dataset.schRun) + "/run", {});
            toast("Task started", "It will appear under Recent runs when it finishes.");
            window.setTimeout(renderSchedulePage, 1500);
        } catch (error) {
            toast("Could not run task", errText(error), "error");
        }
        return;
    }

    const del = t.closest("[data-sch-delete]");
    if (del) {
        const ok = await openDialog({
            eyebrow: "SCHEDULE", title: "Delete task?", danger: true, confirmLabel: "Delete",
            message: "<p>This task will be removed permanently.</p>",
            submit: async function () { await apiDelete("/api/schedules/" + encodeURIComponent(del.dataset.schDelete)); }
        });
        if (ok) { renderSchedulePage(); }
    }
});

document.addEventListener("change", async function (event) {
    const toggle = event.target.closest("[data-sch-toggle]");
    if (toggle) {
        schedulePatch(toggle.dataset.schToggle, { enabled: toggle.checked });
        return;
    }

    const include = event.target.closest("[data-sch-include]");
    if (include) {
        try {
            await apiPost(serverApi(include.dataset.schInclude, "/settings"), { general: { include_in_restart: include.checked } });
            await loadServers();
            renderSchedulePage();
        } catch (error) {
            toast("Could not update server", errText(error), "error");
            include.checked = !include.checked;
        }
    }
});

updateNewServerButton();

/* ============================================================
   SERVER ICON (interactive square cropper -> 64x64 PNG)
   ============================================================ */

const ICON_CROP_VIEWPORT = 300;

let iconCrop = null;

async function loadServerIcon(name) {
    const preview = $("server-icon-preview");
    const removeBtn = $("icon-remove-btn");
    if (!preview) { return; }

    try {
        const response = await fetch(serverApi(name, "/icon"), { cache: "no-store" });
        if (!response.ok) { throw new Error("none"); }
        const blob = await response.blob();
        const dataUrl = await blobToDataUrl(blob);
        preview.innerHTML = '<img class="server-icon-img" alt="Server icon" src="' + dataUrl + '">';
        if (removeBtn) { removeBtn.hidden = false; }
    } catch (error) {
        preview.innerHTML = '<div class="server-icon-placeholder" aria-hidden="true">?</div>';
        if (removeBtn) { removeBtn.hidden = true; }
    }
}

function iconCropModalHtml() {
    return '<div class="modal-backdrop icon-crop-backdrop" id="icon-crop-backdrop">' +
        '<div class="modal icon-crop-modal">' +
        '<div class="modal-header"><div><span class="eyebrow">SERVER ICON</span><h2>Crop &amp; zoom</h2></div>' +
        '<button class="icon-button" type="button" id="icon-crop-cancel-x" aria-label="Close">\u00d7</button></div>' +
        '<p class="detail-panel-description">Drag the image to move it. Zoom with the slider or your scroll wheel. The square becomes a 64\u00d764 PNG.</p>' +
        '<div class="icon-crop-stage">' +
        '<canvas id="icon-crop-canvas" width="' + ICON_CROP_VIEWPORT + '" height="' + ICON_CROP_VIEWPORT + '" class="icon-crop-canvas"></canvas>' +
        '<div class="icon-crop-preview-wrap"><span class="muted">Preview</span>' +
        '<canvas id="icon-crop-preview" width="64" height="64" class="icon-crop-preview"></canvas></div>' +
        '</div>' +
        '<label class="icon-crop-zoom"><span>Zoom</span><input type="range" id="icon-crop-zoom" min="1" max="400" value="100"></label>' +
        '<div class="icon-crop-actions">' +
        '<button class="secondary-button" type="button" id="icon-crop-cancel">Cancel</button>' +
        '<button class="primary-button" type="button" id="icon-crop-save">Save icon</button>' +
        '</div></div></div>';
}

function blobToDataUrl(blob) {
    return new Promise(function (resolve, reject) {
        const reader = new FileReader();
        reader.onload = function () { resolve(reader.result); };
        reader.onerror = function () { reject(new Error("read failed")); };
        reader.readAsDataURL(blob);
    });
}

function openIconCropper(name, file) {
    // Read the file as a data: URL. The panel CSP only allows img sources
    // from 'self', data: and https:, so a blob: object URL would be blocked.
    const reader = new FileReader();
    reader.onload = function () {
        const img = new Image();
        img.onload = function () { startIconCrop(name, img); };
        img.onerror = function () {
            toast("Server icon", "That file could not be read as an image.", "error");
        };
        img.src = reader.result;
    };
    reader.onerror = function () {
        toast("Server icon", "That file could not be read.", "error");
    };
    reader.readAsDataURL(file);
}

function startIconCrop(name, img) {
    const existing = $("icon-crop-backdrop");
    if (existing) { existing.remove(); }

    document.body.insertAdjacentHTML("beforeend", iconCropModalHtml());

    const canvas = $("icon-crop-canvas");
    const ctx = canvas.getContext("2d");
    const previewCanvas = $("icon-crop-preview");
    const previewCtx = previewCanvas.getContext("2d");
    const V = ICON_CROP_VIEWPORT;

    const minScale = V / Math.min(img.naturalWidth, img.naturalHeight);

    iconCrop = {
        name: name,
        img: img,
        canvas: canvas,
        ctx: ctx,
        previewCtx: previewCtx,
        scale: minScale,
        minScale: minScale,
        maxScale: minScale * 12,
        ox: (V - img.naturalWidth * minScale) / 2,
        oy: (V - img.naturalHeight * minScale) / 2,
        dragging: false,
        lastX: 0,
        lastY: 0
    };

    clampIconCrop();
    syncIconZoomSlider();
    renderIconCrop();

    const slider = $("icon-crop-zoom");
    if (slider) { slider.addEventListener("input", onIconZoomSlider); }

    canvas.addEventListener("pointerdown", function (e) {
        if (!iconCrop) { return; }
        iconCrop.dragging = true;
        iconCrop.lastX = e.clientX;
        iconCrop.lastY = e.clientY;
        try { canvas.setPointerCapture(e.pointerId); } catch (error) { /* ignore */ }
    });
    canvas.addEventListener("pointermove", function (e) {
        if (!iconCrop || !iconCrop.dragging) { return; }
        const rect = canvas.getBoundingClientRect();
        const ratio = rect.width ? (V / rect.width) : 1;
        iconCrop.ox += (e.clientX - iconCrop.lastX) * ratio;
        iconCrop.oy += (e.clientY - iconCrop.lastY) * ratio;
        iconCrop.lastX = e.clientX;
        iconCrop.lastY = e.clientY;
        clampIconCrop();
        renderIconCrop();
    });
    const stopDrag = function () { if (iconCrop) { iconCrop.dragging = false; } };
    canvas.addEventListener("pointerup", stopDrag);
    canvas.addEventListener("pointercancel", stopDrag);
    canvas.addEventListener("wheel", function (e) {
        e.preventDefault();
        zoomIconCrop(e.deltaY < 0 ? 1.08 : 1 / 1.08);
    }, { passive: false });

    $("icon-crop-cancel").addEventListener("click", closeIconCropper);
    $("icon-crop-cancel-x").addEventListener("click", closeIconCropper);
    $("icon-crop-save").addEventListener("click", saveIconCrop);
}

function clampIconCrop() {
    const c = iconCrop;
    if (!c) { return; }
    const V = ICON_CROP_VIEWPORT;
    const w = c.img.naturalWidth * c.scale;
    const h = c.img.naturalHeight * c.scale;
    c.ox = Math.min(0, Math.max(V - w, c.ox));
    c.oy = Math.min(0, Math.max(V - h, c.oy));
}

function syncIconZoomSlider() {
    const slider = $("icon-crop-zoom");
    if (!slider || !iconCrop) { return; }
    const span = iconCrop.maxScale - iconCrop.minScale;
    const t = span > 0 ? (iconCrop.scale - iconCrop.minScale) / span : 0;
    slider.value = String(Math.round(1 + t * 399));
}

function onIconZoomSlider(event) {
    const c = iconCrop;
    if (!c) { return; }
    const t = (parseFloat(event.target.value) - 1) / 399;
    const target = c.minScale + t * (c.maxScale - c.minScale);
    zoomIconCrop(target / c.scale);
}

function zoomIconCrop(factor) {
    const c = iconCrop;
    if (!c) { return; }
    const V = ICON_CROP_VIEWPORT;
    const cx = (V / 2 - c.ox) / c.scale;
    const cy = (V / 2 - c.oy) / c.scale;
    const scale = Math.max(c.minScale, Math.min(c.maxScale, c.scale * factor));
    if (scale === c.scale) { return; }
    c.scale = scale;
    c.ox = V / 2 - cx * scale;
    c.oy = V / 2 - cy * scale;
    clampIconCrop();
    syncIconZoomSlider();
    renderIconCrop();
}

function renderIconCrop() {
    const c = iconCrop;
    if (!c) { return; }
    const V = ICON_CROP_VIEWPORT;
    c.ctx.clearRect(0, 0, V, V);
    c.ctx.imageSmoothingQuality = "high";
    c.ctx.drawImage(c.img, c.ox, c.oy, c.img.naturalWidth * c.scale, c.img.naturalHeight * c.scale);

    const sx = -c.ox / c.scale;
    const sy = -c.oy / c.scale;
    const sw = V / c.scale;
    const sh = V / c.scale;
    c.previewCtx.clearRect(0, 0, 64, 64);
    c.previewCtx.drawImage(c.img, sx, sy, sw, sh, 0, 0, 64, 64);
}

function closeIconCropper() {
    const backdrop = $("icon-crop-backdrop");
    if (backdrop) { backdrop.remove(); }
    iconCrop = null;
}

async function saveIconCrop() {
    const c = iconCrop;
    if (!c) { return; }

    const out = document.createElement("canvas");
    out.width = 64;
    out.height = 64;
    out.getContext("2d").drawImage(c.previewCtx.canvas, 0, 0);

    const blob = await new Promise(function (resolve) {
        out.toBlob(resolve, "image/png");
    });
    if (!blob) {
        toast("Server icon", "Could not create the PNG.", "error");
        return;
    }

    const name = c.name;
    const saveBtn = $("icon-crop-save");
    if (saveBtn) { saveBtn.disabled = true; }

    try {
        await apiUploadIcon(serverApi(name, "/icon"), blob);
        closeIconCropper();
        await loadServerIcon(name);
        toast("Server icon", "Icon saved as server-icon.png.");
    } catch (error) {
        toast("Server icon", errText(error), "error");
        if (saveBtn) { saveBtn.disabled = false; }
    }
}

async function apiUploadIcon(path, blob) {
    const response = await fetch(path, {
        method: "POST",
        cache: "no-store",
        headers: { "Content-Type": "image/png" },
        body: blob
    });
    let data = {};
    try { data = await response.json(); } catch (error) { /* ignore */ }
    if (!response.ok || (data && data.success === false)) {
        throw new Error((data && (data.error || data.message))
            || ("Upload failed (" + response.status + ")"));
    }
    return data;
}

document.addEventListener("click", function (event) {
    const uploadBtn = event.target.closest("#icon-upload-btn");
    if (uploadBtn) {
        event.preventDefault();
        const input = $("icon-file-input");
        if (input) { input.click(); }
        return;
    }

    const removeBtn = event.target.closest("#icon-remove-btn");
    if (removeBtn) {
        event.preventDefault();
        const name = state.currentServer;
        if (!name) { return; }
        removeBtn.disabled = true;
        apiDelete(serverApi(name, "/icon")).then(function () {
            toast("Server icon", "Icon removed.");
            return loadServerIcon(name);
        }).catch(function (error) {
            toast("Server icon", errText(error), "error");
        }).finally(function () {
            removeBtn.disabled = false;
        });
    }
});

document.addEventListener("change", function (event) {
    const input = event.target.closest("#icon-file-input");
    if (!input || !input.files || !input.files.length) { return; }
    const name = state.currentServer;
    const file = input.files[0];
    input.value = "";
    if (name && file) { openIconCropper(name, file); }
});



/* ============================================================
   HOSTSTICK SELF-UPDATE
   ============================================================ */

function updateModalClose() {
    const existing = $("update-backdrop");
    if (existing) { existing.remove(); }
}

function openUpdateModal(info) {
    updateModalClose();
    info = info || {};
    const current = escapeHtml(info.current || "?");
    const latest = escapeHtml(info.latest || "?");

    let body;
    if (info.error) {
        body = '<p class="detail-panel-description">' +
            escapeHtml(info.error) + '</p>' +
            '<p class="muted billing-note">Check your internet connection and ' +
            'try again, or see the GitHub releases page.</p>';
    } else if (!info.update_available) {
        body = '<p class="detail-panel-description">You are on the latest ' +
            'version (v' + current + '). Nothing to do.</p>';
    } else {
        body = '<p class="detail-panel-description">A new version of HostStick ' +
            'is available: <strong>v' + latest + '</strong> (you have v' + current + ').</p>' +
            (info.notes
                ? '<p class="muted billing-note">' + escapeHtml(info.notes) + '</p>'
                : '') +
            '<p class="update-warning">All running servers will be stopped to ' +
            'install the update. Your servers, settings and backups are kept.</p>';
    }

    const actions = info.update_available
        ? '<button class="primary-button" type="button" id="update-confirm">Stop servers &amp; update</button>'
        : '';

    document.body.insertAdjacentHTML("beforeend",
        '<div class="modal-backdrop" id="update-backdrop"><div class="modal">' +
        '<div class="modal-header"><div><span class="eyebrow">HOSTSTICK UPDATE</span>' +
        '<h2>Update HostStick</h2></div>' +
        '<button class="icon-button" type="button" id="update-close" aria-label="Close">\u00d7</button></div>' +
        body +
        '<div class="modal-actions">' + actions +
        '<button class="secondary-button" type="button" id="update-cancel">Cancel</button></div>' +
        '</div></div>');

    const close = function () { updateModalClose(); };
    $("update-close").addEventListener("click", close);
    $("update-cancel").addEventListener("click", close);

    const confirm = $("update-confirm");
    if (confirm) {
        confirm.addEventListener("click", async function () {
            confirm.disabled = true;
            confirm.textContent = "Updating\u2026";
            let result = null;
            try {
                result = await apiPost("/api/update/apply", {});
            } catch (error) {
                result = { success: false, message: error.message };
            }
            updateModalClose();
            toast(
                "HostStick update",
                (result && result.message) || "Update finished.",
                (result && result.success) ? "success" : "error"
            );
            if (result && result.success) {
                await loadServers();
            }
        });
    }
}

async function checkForUpdate() {
    let info = null;
    try {
        info = await apiGet("/api/update/check");
    } catch (error) {
        toast("HostStick update", "Could not check for updates: " + error.message, "error");
        return;
    }
    openUpdateModal(info);
}


document.addEventListener("click", function (event) {
    if (event.target.closest("#update-button")) {
        event.preventDefault();
        checkForUpdate();
    }
});


startup();


/* HostStick FABRIC MODS / MODRINTH */
async function checkServerModsSupport(server) {
    const software = String(server.software || "vanilla").toLowerCase();
    if (!isMinecraft(server) || !modrinthKind(software)) return;
    const name = server.name;
    if (state.modsSupport[name] || state.modsSupportRequests.has(name)) return;
    state.modsSupportRequests.add(name);
    try {
        const data = await apiGet(`/api/servers/${encodeURIComponent(name)}/mods`);
        state.modsSupport[name] = data.compatibility || {status:"unavailable",message:"Could not check compatibility."};
    } catch (e) {
        state.modsSupport[name] = {status:"unavailable",message:`Could not check Modrinth: ${errText(e)}`};
    } finally { state.modsSupportRequests.delete(name); }
    if (state.currentServer === name) {
        if (state.currentServerTab === "mods" && state.modsSupport[name].status === "unsupported") state.currentServerTab = "overview";
        renderServerDetail(name);
    }
}

async function renderModsTab(server) {
    const container = $("server-detail-tab-content");
    if (!container) return;
    if (!isMinecraft(server)) { renderGenericModsTab(server); return; }
    const name = server.name;
    container.innerHTML = `<div class="detail-panel"><h3>${modsTabLabel(server.software)}</h3><p>Loading Modrinth and installed files…</p></div>`;
    try {
        const data = await apiGet(`/api/servers/${encodeURIComponent(name)}/mods`);
        if (!$("server-detail-tab-content") || state.currentServerTab !== "mods") return;
        state.modsSupport[name] = data.compatibility || {status:"unavailable",message:"Could not check compatibility."};
        if (data.compatibility && data.compatibility.status === "unsupported") {
            container.innerHTML = `<div class="detail-panel"><h3>${modsTabLabel(server.software)} unavailable</h3><p>${escapeHtml(data.compatibility.message)}</p></div>`; return;
        }
        const installed = Array.isArray(data.installed) ? data.installed : [];
        const kind = data.kind === "plugin" ? "Plugins" : "Mods";
        const label = data.label || softwareLabel(server.software);
        container.innerHTML = `
        <div class="detail-panel mods-panel">
          <h3>${escapeHtml(label)} ${kind}</h3>
          <p class="detail-panel-description">Modrinth results are filtered for Minecraft ${escapeHtml(data.game_version || server.version)} and ${escapeHtml(label)}. ${kind} not listed here can be added manually using the Files tab.</p>
          ${data.compatibility && data.compatibility.status === "unavailable" ? `<div class="mods-notice">${escapeHtml(data.compatibility.message || "Modrinth is temporarily unavailable.")}</div>` : ""}
          <form id="mods-search-form" class="mods-search-form"><input id="mods-search-query" type="search" minlength="2" maxlength="120" placeholder="Search Modrinth ${kind.toLowerCase()}…" required><button class="primary-button" type="submit">Search</button></form>
          <div id="mods-search-message" class="mods-notice" hidden></div><div id="mods-search-results" class="mods-results"></div>
          <div class="mods-installed-heading"><h3>Installed JAR files</h3><span>${installed.length} file(s)</span></div>
          ${installed.length ? `<div class="mods-installed-list">${installed.map(x => `<div class="mods-installed-row"><div class="mods-file-info"><strong>${escapeHtml(x.filename)}</strong><span>${formatBytes(x.size_bytes || 0)}</span></div><button type="button" class="danger-button" data-mod-action="remove" data-mod-filename="${escapeHtml(x.filename)}">Remove</button></div>`).join("")}</div>` : `<p class="mods-empty">No JAR files found. You can add compatible JARs through the Files tab.</p>`}
          <p class="mods-footnote">Install and remove require the server to be stopped. HostStick saves a dated safety copy first. Restart the server manually after changes.</p>
        </div>`;
    } catch (e) {
        if ($("server-detail-tab-content")) container.innerHTML = `<div class="detail-panel"><h3>Unable to load ${modsTabLabel(server.software).toLowerCase()}</h3><p>${escapeHtml(errText(e))}</p></div>`;
    }
}
/* ---- generic (non-Minecraft) mods: file drop-in ---- */

async function renderGenericModsTab(server) {
    const container = $("server-detail-tab-content");
    if (!container) return;

    const entry = gameEntry(serverTypeOf(server)) || {};
    const dir = entry.mods_dir;
    const hasLists = !!(entry.mod_lists && entry.mod_lists.length);

    container.innerHTML = '<div class="detail-panel"><h3>Mods</h3>' +
        '<p class="detail-panel-description">Loading mods…</p></div>';

    let entries = [];
    let missing = false;

    if (dir) {
        try {
            const data = await apiGet(
                serverApi(server.name, "/files?path=" + encodeURIComponent(dir))
            );
            entries = (data && Array.isArray(data.entries))
                ? data.entries.filter(function (x) { return x.type === "file"; })
                : [];
        } catch (error) {
            missing = true;
        }
    }

    let listsData = null;
    if (hasLists) {
        try {
            listsData = await apiGet(serverApi(server.name, "/game-mods"));
        } catch (error) {
            listsData = { lists: [] };
        }
    }

    if (!$("server-detail-tab-content") || state.currentServerTab !== "mods"
        || state.currentServer !== server.name) {
        return;
    }

    container.innerHTML = genericModsHtml(server, dir, entries, missing, listsData);
}


function genericModsHtml(server, dir, entries, missing, listsData) {
    const label = typeLabel(serverTypeOf(server));
    const busy = serverIsBusy(server);

    let sections = "";

    if (listsData) {
        sections += managedListsHtml(listsData.lists, "/game-mods");
    }

    if (dir) {
        const rows = entries.map(function (entry) {
            return '<div class="mods-installed-row"><div class="mods-file-info"><strong>' +
                escapeHtml(entry.name) + '</strong><span>' +
                formatBytes(entry.size_bytes || 0) + '</span></div>' +
                '<button type="button" class="danger-button" data-gmod-action="remove" data-gmod-file="' +
                escapeHtml(entry.name) + '">Remove</button></div>';
        }).join("");

        let body;

        if (missing) {
            body = '<p class="mods-empty">The mods folder (<code>' + escapeHtml(dir) +
                '</code>) does not exist yet. Upload a mod file and it will be created, ' +
                'or install the server files first.</p>';
        } else if (!entries.length) {
            body = '<p class="mods-empty">No mod files installed yet. Upload one below.</p>';
        } else {
            body = '<div class="mods-installed-list">' + rows + '</div>';
        }

        sections += '<div class="cfg-section"><h4>Mod files <span class="muted">(' +
            entries.length + ')</span></h4>' +
            '<p class="detail-panel-description">Files live in <code>' + escapeHtml(dir) +
            '</code> inside this server\u2019s folder.</p>' +
            '<div class="gmod-actions"><button class="primary-button" type="button" ' +
            'data-gmod-action="upload">\u2191 Upload mod file</button>' +
            '<input type="file" id="gmod-upload-input" multiple hidden>' +
            (busy ? '<span class="install-meta">Stop the server before changing mods.</span>' : '') +
            '</div>' + body + '</div>';
    }

    return '<div class="detail-panel mods-panel"><h3>' + escapeHtml(label) + ' Mods</h3>' +
        (sections || '<p class="mods-empty">No mod options for this game.</p>') +
        '<p class="mods-footnote">Restart the server after changing mods.</p></div>';
}


async function gmodUpload(name, files) {
    const entry = gameEntry(serverTypeOf(findServer(name))) || {};
    const dir = entry.mods_dir;
    let uploaded = 0;

    for (const file of Array.from(files || [])) {
        if (file.size > MAX_UPLOAD_BYTES) {
            toast("Upload skipped", file.name + " is larger than 512 MiB.", "error");
            continue;
        }
        try {
            await apiUpload(
                serverApi(name, "/upload?path=" + encodeURIComponent(dir + "/" + file.name)),
                file
            );
            uploaded += 1;
        } catch (error) {
            toast("Upload failed", errText(error), "error");
        }
    }

    if (uploaded) {
        toast("Mods uploaded", uploaded + " file(s) added.");
        const server = findServer(name);
        if (server && state.currentServerTab === "mods") { renderGenericModsTab(server); }
    }
}


document.addEventListener("click", async function (event) {
    const button = event.target.closest("[data-gmod-action]");
    if (!button) { return; }
    event.preventDefault();

    const name = state.currentServer;
    if (!name) { return; }

    const action = button.dataset.gmodAction;

    if (action === "upload") {
        $("gmod-upload-input")?.click();
        return;
    }

    if (action === "remove") {
        const entry = gameEntry(serverTypeOf(findServer(name))) || {};
        const dir = entry.mods_dir;
        const file = button.dataset.gmodFile;

        const ok = await openDialog({
            eyebrow: "MODS",
            title: "Remove mod file?",
            danger: true,
            confirmLabel: "Remove",
            message: '<p><strong>' + escapeHtml(file) + '</strong> will be deleted from this server.</p>'
        });

        if (!ok) { return; }

        try {
            await apiDelete(serverApi(name, "/file?path=" + encodeURIComponent(dir + "/" + file)));
            toast("Mod removed", file);
            const server = findServer(name);
            if (server && state.currentServerTab === "mods") { renderGenericModsTab(server); }
        } catch (error) {
            toast("Could not remove mod", errText(error), "error");
        }
    }
});


document.addEventListener("change", function (event) {
    if (event.target && event.target.id === "gmod-upload-input") {
        const name = state.currentServer;
        if (name && event.target.files && event.target.files.length) {
            gmodUpload(name, event.target.files);
        }
        event.target.value = "";
    }
});


const hoststickRenderServerTabBeforeMods = renderServerTab;
renderServerTab = function(server, tab) {
    if (tab === "mods") { renderModsTab(server); return; }
    hoststickRenderServerTabBeforeMods(server, tab);
};

document.addEventListener("submit", async event => {
    const form = event.target.closest("#mods-search-form");
    if (!form) return;
    event.preventDefault();
    const server = findServer(state.currentServer), input = $("mods-search-query");
    const results = $("mods-search-results"), message = $("mods-search-message");
    if (!server || !input || !results || !message) return;
    const q = input.value.trim();
    message.hidden = false; message.textContent = "Searching Modrinth…"; results.innerHTML = "";
    try {
        const data = await apiGet(`/api/servers/${encodeURIComponent(server.name)}/mods/search?q=${encodeURIComponent(q)}`);
        message.textContent = data.message || `${(data.hits || []).length} result(s) found.`;
        const hits = Array.isArray(data.hits) ? data.hits : [];
        results.innerHTML = hits.length ? hits.map(x => `<article class="mods-result-card"><div class="mods-result-top">${x.icon_url ? `<img class="mods-result-icon" src="${escapeHtml(x.icon_url)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : ""}<div class="mods-result-info"><strong>${escapeHtml(x.title || x.slug)}</strong><span>by ${escapeHtml(x.author || "Unknown")} · ${Number(x.downloads || 0).toLocaleString()} downloads</span></div></div><p>${escapeHtml(x.description || "No description.")}</p><div class="mods-result-actions"><a href="${escapeHtml(x.project_url || "https://modrinth.com")}" target="_blank" rel="noopener noreferrer">View on Modrinth ↗</a><button type="button" class="primary-button" data-mod-action="install" data-mod-project="${escapeHtml(x.project_id)}">Install</button></div></article>`).join("") : `<p class="mods-empty">No matching Fabric mods were found.</p>`;
    } catch (e) { message.textContent = `Search failed: ${errText(e)}`; }
});

document.addEventListener("click", async event => {
    const button = event.target.closest("[data-mod-action]");
    if (!button) return;
    const server = findServer(state.currentServer);
    if (!server) return;
    if (button.dataset.modAction === "install") {
        const project_id = button.dataset.modProject;
        if (!project_id) return;
        setButtonBusy(button, "Installing\u2026");
        try {
            const result = await apiPost(`/api/servers/${encodeURIComponent(server.name)}/mods/install`, {project_id});
            toast("Mods", result.message || "Installation finished.");
            await renderModsTab(server);
        } catch (e) { toast("Mod install failed", errText(e), "error"); }
        finally { clearButtonBusy(button); }
    } else if (button.dataset.modAction === "remove") {
        const filename = button.dataset.modFilename;
        if (!filename || !confirm(`Remove ${filename}? HostStick will back up the mods folder first. You must restart the server manually afterward.`)) return;
        button.disabled = true;
        try {
            const result = await apiPost(`/api/servers/${encodeURIComponent(server.name)}/mods/remove`, {filename});
            alert(result.message || "Mod removed.");
            await renderModsTab(server);
        } catch (e) { alert(`Could not remove mod: ${errText(e)}`); }
        finally { button.disabled = false; }
    }
});


/* ============================================================
   HostStick GAME REGISTRY
   Registry-driven new-server dialog, per-type config tab and
   per-type tab visibility.
   ============================================================ */

function loadGames() {
    if (state.games) { return Promise.resolve(state.games); }
    if (state.gamesPromise) { return state.gamesPromise; }

    state.gamesPromise = apiGet("/api/games").then(function (data) {
        state.games = (data && Array.isArray(data.types)) ? data.types : [];
        state.gamesPromise = null;
        return state.games;
    }).catch(function (error) {
        state.gamesPromise = null;
        throw error;
    });

    return state.gamesPromise;
}

function gameEntry(typeId) {
    if (!state.games) { return null; }
    return state.games.find(function (entry) {
        return entry.id === typeId;
    }) || null;
}

function serverTypeOf(server) {
    return String((server && (server.type || server.server_type)) || "");
}

function typeLabel(typeId) {
    const entry = gameEntry(typeId);
    return (entry && entry.label) ? entry.label : (typeId || "generic");
}

function tabsForServer(server) {
    const type = serverTypeOf(server);
    if (!type || type === "test") { return null; }
    const entry = gameEntry(type);
    if (!entry || !Array.isArray(entry.tabs)) { return null; }
    const tabs = entry.tabs.slice();
    // Every game with installable versions gets an Installation tab
    // (Minecraft keeps its own library page instead).
    if (entry.versions && type !== "minecraft" && !tabs.includes("installations")) {
        const at = tabs.indexOf("overview");
        tabs.splice(at === -1 ? 0 : at + 1, 0, "installations");
    }
    // Only show Players where the game actually has player lists.
    if (type !== "minecraft" && !(entry.player_lists && entry.player_lists.length)) {
        const pi = tabs.indexOf("players");
        if (pi !== -1) { tabs.splice(pi, 1); }
    }
    return tabs;
}

/* ---------- (A) registry-driven new-server dialog ---------- */

const CREATE_FIELD_META = {
    server_name: ["Server name", "text"],
    world_name: ["World name", "text"],
    password: ["Password", "password"],
    admin_password: ["Admin password", "password"],
    public: ["Public", "bool"],
    command: ["Launch command", "text"],
    working_directory: ["Working directory", "text"],
    port: ["Port", "number"],

    // Settings-compatible keys (values flow straight into Configuration).
    ServerName: ["Server name", "text"],
    ServerPassword: ["Password", "password"],
    AdminPassword: ["Admin password", "password"],
    ServerPlayerMaxNum: ["Max players", "number"],
    ServerMaxPlayerCount: ["Max players", "number"],
    MaxPlayers: ["Max players", "number"],
    maxplayers: ["Max players", "number"],
    max_players: ["Max players", "number"],
    SessionName: ["Session name", "text"],
    cluster_name: ["Cluster name", "text"],
    GameWorld: ["World", "text"],
    worldname: ["World name", "text"],
    name: ["Server name", "text"],
    game_password: ["Password", "password"],
    hostname: ["Server name", "text"],
    sv_password: ["Password", "password"],
    "server.hostname": ["Server name", "text"],
    "server.maxplayers": ["Max players", "number"],
    "server.seed": ["World seed", "number"],
    "rcon.password": ["Rcon password", "password"]
};

function createFieldMeta(key) {
    if (CREATE_FIELD_META[key]) { return CREATE_FIELD_META[key]; }
    const label = String(key)
        .replace(/[_-]+/g, " ")
        .replace(/\b\w/g, function (letter) { return letter.toUpperCase(); });
    return [label, "text"];
}

function createFieldHtml(key) {
    const meta = createFieldMeta(key);
    const label = escapeHtml(meta[0]);
    const type = meta[1];
    const attr = 'data-create-field="' + escapeHtml(key) + '"';

    if (type === "bool") {
        return '<label class="form-check cfg-check"><input type="checkbox" ' + attr +
            '><span>' + label + '</span></label>';
    }

    if (type === "number") {
        return '<label class="form-field"><span>' + label +
            '</span><input type="number" min="0" ' + attr + '></label>';
    }

    return '<label class="form-field"><span>' + label + '</span><input type="' + type +
        '" ' + attr + '></label>';
}

function populateCreateTypes() {
    const select = $("create-type");
    if (!select || !state.games) { return; }

    const current = select.value;

    select.innerHTML = state.games.map(function (entry) {
        return '<option value="' + escapeHtml(entry.id) + '">' +
            escapeHtml(entry.label || entry.id) + '</option>';
    }).join("");

    if (state.games.some(function (entry) { return entry.id === current; })) {
        select.value = current;
    }

    // With a single supported type there is nothing to choose.
    const field = select.closest("label");
    if (field) {
        field.classList.toggle("sb-hidden", state.games.length <= 1);
    }
}

function renderCreateFields(typeId) {
    const isMc = typeId === "minecraft";

    document.querySelectorAll(".create-minecraft-only").forEach(function (element) {
        element.classList.toggle("sb-hidden", !isMc);
    });

    const entry = gameEntry(typeId);

    const hint = $("create-type-hint");
    if (hint) {
        hint.textContent = (entry && entry.summary) ? entry.summary : "";
    }

    const host = $("create-type-fields");
    if (!host) { return; }

    if (isMc || !entry) {
        host.innerHTML = "";
        return;
    }

    const fields = Array.isArray(entry.create_fields) ? entry.create_fields : [];
    host.innerHTML = fields.map(createFieldHtml).join("");
}

async function prepareCreateDialog() {
    try {
        await loadGames();
    } catch (error) {
        /* registry unavailable: keep the Minecraft-only dialog */
    }
    populateCreateTypes();
    const select = $("create-type");
    renderCreateFields(select ? select.value : "minecraft");
}

$("create-type")?.addEventListener("change", function (event) {
    renderCreateFields(event.target.value);
});

/* ---------- (B) per-type configuration tab ---------- */

function typeSettingHtml(setting, values) {
    const key = escapeHtml(setting.key);
    const label = escapeHtml(setting.label || setting.key);
    const type = setting.type || "text";
    const raw = values ? values[setting.key] : undefined;
    const help = setting.help ? '<small>' + escapeHtml(setting.help) + '</small>' : "";
    const fileNote = setting.file
        ? '<small>Written to ' + escapeHtml(setting.file) + '</small>'
        : "";
    const attr = 'data-typeset-key="' + key + '"';

    if (type === "bool") {
        const on = raw === true || raw === "true" || raw === 1 || raw === "1";
        return '<label class="form-check cfg-check"><input type="checkbox" ' + attr +
            ' data-orig="' + (on ? "true" : "false") + '"' + (on ? " checked" : "") +
            '><span><strong>' + label + '</strong>' + help + fileNote + '</span></label>';
    }

    const value = (raw === undefined || raw === null) ? "" : String(raw);
    const inputType = type === "password" ? "password" : (type === "number" ? "number" : "text");

    return '<label class="form-field"><span>' + label + '</span><input type="' + inputType +
        '" ' + attr + ' value="' + escapeHtml(value) + '">' + help + fileNote + '</label>';
}

async function renderTypeConfigTab(server) {
    const container = $("server-detail-tab-content");
    if (!container) { return; }

    const name = server.name;

    container.innerHTML = '<div class="detail-panel">' +
        emptyStateHtml("Loading settings\u2026", "") + '</div>';

    let data;
    try {
        data = await apiGet(serverApi(name, "/type-settings"));
    } catch (error) {
        if ($("server-detail-tab-content") && state.currentServerTab === "configuration") {
            $("server-detail-tab-content").innerHTML =
                '<div class="detail-panel">' +
                emptyStateHtml("Unable to load settings", errText(error)) + '</div>';
        }
        return;
    }

    const target = $("server-detail-tab-content");
    if (!target || state.currentServerTab !== "configuration" || state.currentServer !== name) {
        return;
    }

    const settings = Array.isArray(data.settings) ? data.settings : [];
    const values = data.values || {};
    const general = data.general || {};

    let html = '<div class="detail-panel cfg-panel"><div class="cfg-top"><div><h3>Configuration</h3>' +
        '<p class="detail-panel-description">' +
        escapeHtml(typeLabel(serverTypeOf(server))) +
        ' settings for this server type.</p></div>' +
        '<button class="primary-button" type="button" data-typeset-save>Save changes</button></div>';

    if (!settings.length) {
        html += '<p class="detail-panel-description">This server type has no game-specific ' +
            'settings yet. You can edit its files directly from the Files tab.</p>';
    } else {
        html += '<div class="cfg-section"><h4>Game settings</h4><div class="cfg-grid">' +
            settings.map(function (setting) {
                return typeSettingHtml(setting, values);
            }).join("") + '</div></div>';
    }

    html += '<div class="cfg-section"><h4>Resources</h4><div class="cfg-grid">' +
        '<label class="form-field"><span>Minimum memory (MB)</span>' +
        '<input id="cfg-mem-min" type="number" min="0" data-general-key="memory_min_mb" value="' +
        escapeHtml(String(general.memory_min_mb || "")) + '">' +
        '<div class="mem-presets">' + memPresetsHtml("cfg-mem-min") + '</div></label>' +
        '<label class="form-field"><span>Maximum memory (MB)</span>' +
        '<input id="cfg-mem-max" type="number" min="0" data-general-key="memory_max_mb" value="' +
        escapeHtml(String(general.memory_max_mb || "")) + '">' +
        '<div class="mem-presets">' + memPresetsHtml("cfg-mem-max") + '</div></label>' +
        '</div>' +
        '<label class="form-check cfg-check"><input type="checkbox" data-general-key="include_in_restart"' +
        (general.include_in_restart ? " checked" : "") +
        '><span><strong>Include in scheduled restart group</strong>' +
        '<small>Restarted by the scheduled restart task on the Schedule page.</small></span></label>' +
        '</div>';

    html += '</div>';
    target.innerHTML = html;
}

document.addEventListener("click", async function (event) {
    const installButton = event.target.closest("[data-install-start]");

    if (installButton) {
        event.preventDefault();

        const name = installButton.dataset.installStart;

        installButton.disabled = true;
        installButton.textContent = "Starting…";

        try {
            await apiPost(serverApi(name, "/install"), {});
            toast("Installing server files", "This can take a while.");
            refreshInstallCard(name);
        } catch (error) {
            toast("Could not start install", errText(error), "error");
            installButton.disabled = false;
            installButton.textContent = "Install server files";
        }

        return;
    }

    const button = event.target.closest("[data-typeset-save]");
    if (!button) { return; }
    event.preventDefault();

    const name = state.currentServer;
    if (!name) { return; }

    const values = {};
    document
        .querySelectorAll("#server-detail-tab-content [data-typeset-key]")
        .forEach(function (element) {
            values[element.dataset.typesetKey] =
                element.type === "checkbox" ? element.checked : element.value;
        });

    const general = {};
    document
        .querySelectorAll("#server-detail-tab-content [data-general-key]")
        .forEach(function (element) {
            general[element.dataset.generalKey] =
                element.type === "checkbox" ? element.checked : element.value;
        });

    button.disabled = true;
    try {
        await apiPost(serverApi(name, "/type-settings"), {
            settings: values,
            general: general
        });
        toast("Settings saved", name);
        const server = findServer(name);
        if (server && state.currentServerTab === "configuration") {
            renderTypeConfigTab(server);
        }
    } catch (error) {
        toast("Could not save settings", errText(error), "error");
    } finally {
        button.disabled = false;
    }
});

const _renderServerTabBeforeTypeConfig = renderServerTab;
renderServerTab = function (server, tab) {
    if (tab === "configuration" && !isMinecraft(server)) {
        renderTypeConfigTab(server);
        return;
    }
    if (tab === "installations" && !isMinecraft(server)) {
        renderInstallationsTab(server);
        return;
    }
    if (tab === "players" && !isMinecraft(server)) {
        renderGamePlayersTab(server);
        return;
    }
    _renderServerTabBeforeTypeConfig(server, tab);
};


/* ---------- (C) per-game Installation tab ---------- */

async function renderInstallationsTab(server) {
    const container = $("server-detail-tab-content");
    if (!container) { return; }

    const name = server.name;

    container.innerHTML = '<div class="detail-panel">' +
        emptyStateHtml("Loading installation\u2026", "") + '</div>';

    let info;
    try {
        info = await apiGet(serverApi(name, "/install"));
    } catch (error) {
        if ($("server-detail-tab-content") && state.currentServerTab === "installations") {
            $("server-detail-tab-content").innerHTML =
                '<div class="detail-panel">' +
                emptyStateHtml("Unable to load installation", errText(error)) + '</div>';
        }
        return;
    }

    if (!$("server-detail-tab-content") || state.currentServerTab !== "installations"
        || state.currentServer !== name) {
        return;
    }

    container.innerHTML = installationsHtml(server, info);

    if (info.job && info.job.state === "running") {
        window.setTimeout(function () {
            const current = findServer(name);
            if (current && state.currentServerTab === "installations" && state.currentServer === name) {
                renderInstallationsTab(current);
            }
        }, 2000);
    }
}


function installationsHtml(server, info) {
    const job = info.job || {};
    const running = job.state === "running";
    const log = Array.isArray(job.log) ? job.log : [];
    const isSteam = !!info.appid;

    const statusHtml = info.installed
        ? '<strong>Installed</strong>'
        : '<strong>Not installed</strong>';

    let controls = "";

    if (isSteam) {
        controls =
            '<label class="form-field"><span>Beta branch (optional)</span>' +
            '<input type="text" id="install-beta" placeholder="e.g. public-test" value="' +
            escapeHtml(info.beta || "") + '"></label>' +
            '<div class="install-actions">' +
            (running
                ? '<button class="primary-button" type="button" disabled>Working\u2026</button>'
                : '<button class="primary-button" type="button" data-install-run="' +
                  escapeHtml(server.name) + '">' +
                  (info.installed ? "Update files" : "Install files") + '</button>') +
            (info.installed && !running
                ? '<button class="danger-button" type="button" data-install-remove="' +
                  escapeHtml(server.name) + '">Uninstall files</button>'
                : "") +
            '</div>';
    } else {
        controls = '<p class="detail-panel-description">This game is not installed from ' +
            'Steam. Add its server files through the Files tab, then start the server.</p>';
    }

    const logHtml = log.length
        ? '<pre class="install-log">' + escapeHtml(log.slice(-40).join("\n")) + '</pre>'
        : "";

    return '<div class="detail-panel">' +
        '<h3>Installation</h3>' +
        '<p class="detail-panel-description">Server files for ' +
        escapeHtml(info.label || server.name) + '. Nothing is installed by default.</p>' +
        '<div class="info-row"><span>STATUS</span>' + statusHtml + '</div>' +
        (isSteam
            ? '<div class="info-row"><span>STEAM APP</span><strong>' +
              escapeHtml(String(info.appid)) + '</strong></div>'
            : "") +
        (job.state === "error"
            ? '<div class="mods-notice">The last install attempt failed. ' +
              'See the log below.</div>'
            : "") +
        controls + logHtml +
        '<p class="mods-footnote">Installs use SteamCMD and can take a while. ' +
        'Stop the server before installing or updating.</p>' +
        '</div>';
}


document.addEventListener("click", async function (event) {
    const runButton = event.target.closest("[data-install-run]");

    if (runButton) {
        event.preventDefault();

        const name = runButton.dataset.installRun;
        const betaField = $("install-beta");
        const beta = betaField ? betaField.value.trim() : "";

        runButton.disabled = true;
        runButton.textContent = "Starting\u2026";

        try {
            await apiPost(serverApi(name, "/install"), { beta: beta });
            toast("Install started", "This can take a while.");
            const server = findServer(name);
            if (server && state.currentServerTab === "installations") {
                renderInstallationsTab(server);
            }
        } catch (error) {
            toast("Could not start install", errText(error), "error");
            runButton.disabled = false;
        }

        return;
    }

    const removeButton = event.target.closest("[data-install-remove]");

    if (removeButton) {
        event.preventDefault();

        const name = removeButton.dataset.installRemove;

        const ok = await openDialog({
            eyebrow: "INSTALLATION",
            title: "Uninstall server files?",
            danger: true,
            confirmLabel: "Uninstall",
            message: "<p>This deletes the installed game files for <strong>" +
                escapeHtml(name) + "</strong>. Your HostStick settings, logs and " +
                "backups are kept.</p>"
        });

        if (!ok) { return; }

        try {
            await apiDelete(serverApi(name, "/install"));
            toast("Files removed", name);
            const server = findServer(name);
            if (server && state.currentServerTab === "installations") {
                renderInstallationsTab(server);
            }
        } catch (error) {
            toast("Could not uninstall", errText(error), "error");
        }
    }
});

/* ---------- (D) per-game player lists ---------- */

async function renderGamePlayersTab(server) {
    const container = $("server-detail-tab-content");
    if (!container) { return; }

    const name = server.name;

    container.innerHTML = '<div class="detail-panel">' +
        emptyStateHtml("Loading player lists\u2026", "") + '</div>';

    let data;
    try {
        data = await apiGet(serverApi(name, "/game-players"));
    } catch (error) {
        if ($("server-detail-tab-content") && state.currentServerTab === "players") {
            $("server-detail-tab-content").innerHTML =
                '<div class="detail-panel">' +
                emptyStateHtml("Unable to load player lists", errText(error)) + '</div>';
        }
        return;
    }

    if (!$("server-detail-tab-content") || state.currentServerTab !== "players"
        || state.currentServer !== name) {
        return;
    }

    container.innerHTML = gamePlayersHtml(server, data);
}


/* Shared renderer for simple add/remove lists (players + workshop mods). */
function managedListsHtml(lists, route) {
    const items = Array.isArray(lists) ? lists : [];

    if (!items.length) { return ""; }

    return items.map(function (list) {
        const entries = Array.isArray(list.entries) ? list.entries : [];

        const rows = entries.map(function (entry) {
            return '<div class="mods-installed-row"><div class="mods-file-info"><strong>' +
                escapeHtml(entry) + '</strong></div>' +
                '<button type="button" class="danger-button" data-list-route="' +
                escapeHtml(route) + '" data-list-action="remove" data-list-key="' +
                escapeHtml(list.key) + '" data-list-value="' + escapeHtml(entry) +
                '">Remove</button></div>';
        }).join("");

        return '<div class="cfg-section"><h4>' + escapeHtml(list.label) +
            ' <span class="muted">(' + entries.length + ')</span></h4>' +
            (list.help
                ? '<p class="detail-panel-description">' + escapeHtml(list.help) + '</p>'
                : "") +
            '<form class="pm-form pm-add" data-list-route="' + escapeHtml(route) +
            '" data-list-key="' + escapeHtml(list.key) + '">' +
            '<input type="text" name="value" placeholder="Add entry" ' +
            'autocomplete="off" required><button class="primary-button" type="submit">Add</button></form>' +
            '<div class="mods-installed-list">' +
            (rows || '<p class="mods-empty">Nothing yet.</p>') + '</div></div>';
    }).join("");
}


function gamePlayersHtml(server, data) {
    return '<div class="detail-panel"><h3>Players</h3>' +
        '<p class="detail-panel-description">Player lists for ' +
        escapeHtml(typeLabel(serverTypeOf(server))) + '.</p>' +
        (managedListsHtml(data.lists, "/game-players") ||
            '<p class="mods-empty">No player lists are configured for this game.</p>') +
        '<p class="mods-footnote">These lists are stored in the files listed above and are ' +
        'read by the game when it starts.</p></div>';
}


document.addEventListener("submit", async function (event) {
    const form = event.target.closest("[data-list-route]");
    if (!form) { return; }
    event.preventDefault();

    const name = state.currentServer;
    if (!name) { return; }

    const input = form.querySelector('input[name="value"]');
    const value = input ? input.value.trim() : "";
    if (!value) { return; }

    const button = form.querySelector("button");
    if (button) { button.disabled = true; }

    try {
        await apiPost(serverApi(name, form.dataset.listRoute), {
            list: form.dataset.listKey,
            action: "add",
            value: value
        });
        toast("Added", value);
        if (findServer(name)) { renderServerDetail(name); }
    } catch (error) {
        toast("Could not add", errText(error), "error");
        if (button) { button.disabled = false; }
    }
});


document.addEventListener("click", async function (event) {
    const button = event.target.closest('[data-list-action="remove"]');
    if (!button) { return; }
    event.preventDefault();

    const name = state.currentServer;
    if (!name) { return; }

    const ok = await openDialog({
        eyebrow: "REMOVE",
        title: "Remove entry?",
        danger: true,
        confirmLabel: "Remove",
        message: '<p><strong>' + escapeHtml(button.dataset.listValue) +
            '</strong> will be removed from this list.</p>'
    });

    if (!ok) { return; }

    try {
        await apiPost(serverApi(name, button.dataset.listRoute), {
            list: button.dataset.listKey,
            action: "remove",
            value: button.dataset.listValue
        });
        toast("Removed", button.dataset.listValue);
        if (findServer(name)) { renderServerDetail(name); }
    } catch (error) {
        toast("Could not remove", errText(error), "error");
    }
});

/* ---------- password show / hide ---------- */

function decoratePasswordFields(root) {
    const scope = root && root.querySelectorAll ? root : document;

    scope
        .querySelectorAll('input:not([data-pw-toggle])')
        .forEach(function (input) {
            const hint = [
                input.id,
                input.name,
                input.getAttribute("placeholder") || ""
            ].join(" ").toLowerCase();

            const secretText = input.type === "text" &&
                /(password|passwd|secret|api[-_ ]?key|access[-_ ]?key|private[-_ ]?key|token)/.test(hint);

            if (input.type !== "password" && !secretText) {
                return;
            }

            input.setAttribute("data-pw-toggle", "1");

            // Secrets start hidden, whether they arrived as a password input
            // or as a text field whose name/placeholder says it is a secret.
            if (input.type !== "password") {
                input.type = "password";
            }

            const wrapper = document.createElement("span");
            wrapper.className = "password-field";
            input.parentNode.insertBefore(wrapper, input);
            wrapper.appendChild(input);

            const button = document.createElement("button");
            button.type = "button";
            button.className = "password-toggle";
            button.textContent = "👁";
            button.title = "Show secret";
            button.setAttribute("aria-label", "Show secret");
            wrapper.appendChild(button);

            button.addEventListener("click", function (event) {
                event.preventDefault();
                const showing = input.type === "text";
                input.type = showing ? "password" : "text";
                button.textContent = showing ? "👁" : "🙈";
                button.title = showing ? "Show secret" : "Hide secret";
                button.setAttribute(
                    "aria-label",
                    showing ? "Show secret" : "Hide secret"
                );
            });
        });
}


const passwordObserver = new MutationObserver(function (mutations) {
    for (const mutation of mutations) {
        for (const node of mutation.addedNodes) {
            if (node.nodeType !== 1) { continue; }
            if (node.matches && node.matches('input')) {
                decoratePasswordFields(node.parentNode || document);
            } else {
                decoratePasswordFields(node);
            }
        }
    }
});

passwordObserver.observe(document.body, { childList: true, subtree: true });

decoratePasswordFields(document);

/* ---------- registry warm-up ---------- */

loadGames().then(function () {
    if (state.currentServer) {
        renderServerDetail(state.currentServer);
    }
}).catch(function () {
    /* keep default tabs if the registry is unavailable */
});


/* ============================================================
   FIRST-RUN WELCOME + GUIDED TOUR  (2026-12-15, v3)
   ============================================================ */

// Legacy per-browser fallback only; the real flag is stored on the drive
// (config/panel-prefs.json) so the tour runs once ever, not once per IP/port.
const TOUR_KEY = "hoststick.tourSeen.v1";

function tourNav(route) {
    return '.main-nav [data-route="' + route + '"]';
}

// advance: "click" = the user must click the highlighted control (the lesson);
//          "next"  = an information step with a Next button.
// skippable: only shown for steps it is reasonable to skip (long installs).
// route/tab: the state the step expects — the engine forces it back if the
//            user wanders off, so the tour can never get stuck out of place.
const TOUR_STEPS = [
    {
        selector: tourNav("/minecraft"),
        title: "Start with Versions",
        text: "Everything starts in the sidebar on the left. Click Versions — that is where you download a Minecraft version.",
        advance: "click",
        route: "/"
    },
    {
        selector: "#version-software-filter",
        title: "Pick your software",
        text: "Choose what you want to run: Paper, Fabric, Forge, Sponge and more. Paper is a fast, friendly default. The Show snapshots switch reveals pre-release versions.",
        advance: "next",
        route: "/minecraft"
    },
    {
        selector: "[data-install-version]",
        title: "Install a version",
        text: "Pick the newest release in the list and press Install. The button turns dark green and says Installing, and the progress bar appears at the bottom of the screen. (You can skip this step if you like — the install can take a while.)",
        advance: "click",
        skippable: true,
        route: "/minecraft"
    },
    {
        selector: tourNav("/servers"),
        title: "Now open Servers",
        text: "Use the sidebar again — click Servers. The sidebar is how you move around HostStick at any time.",
        advance: "click",
        route: "/minecraft"
    },
    {
        selector: "#servers-new-button",
        title: "Create your server",
        text: "Press + New Server to build a server around the version you installed.",
        advance: "click",
        route: "/servers"
    },
    {
        selector: "#create-name",
        title: "Name your server",
        text: "Give your server a name — this is what you and your friends will see everywhere.",
        advance: "next",
        route: "/servers"
    },
    {
        selector: "#create-memory-max",
        title: "Give it memory",
        text: "Memory is the most important setting. Maximum memory is how much RAM Minecraft may use — 2048 to 4096 MB is plenty for vanilla or Paper, and modpacks want 6144 to 8192 MB. Minimum memory is just the starting amount.",
        advance: "next",
        route: "/servers"
    },
    {
        selector: "#create-submit",
        title: "Build it",
        text: "Press Create Server. HostStick writes the config and opens your new server.",
        advance: "click",
        route: "/servers"
    },
    {
        selector: '[data-server-tab="configuration"]',
        title: "Open Configuration",
        text: "The tabs across the top switch between the parts of a server. Click Configuration.",
        advance: "click",
        route: "#current-server"
    },
    {
        selector: "#cfg-sec-resources",
        title: "Memory and restarts",
        text: "Minimum memory is where Minecraft starts; Maximum memory is the ceiling it can grow to. Lower it if the machine is struggling, raise it for big modpacks. The checkbox adds this server to the scheduled restart group.",
        advance: "next",
        route: "#current-server",
        tab: "configuration"
    },
    {
        selector: "#cfg-sec-general",
        title: "General settings",
        text: "Server message (MOTD) is the line players read in their multiplayer list. Max players caps how many can join, Difficulty sets easy, normal or hard, and Default game mode decides survival, creative and so on. Force game mode locks everyone to it.",
        advance: "next",
        route: "#current-server",
        tab: "configuration"
    },
    {
        selector: "#cfg-sec-world",
        title: "World settings",
        text: "Render distance and Simulation distance trade performance for how far players see and how much the world ticks — lower them if the server lags. Spawn protection guards the area around spawn, Allow flight enables flying in survival, and World seed sets the terrain (leave it blank for a random world).",
        advance: "next",
        route: "#current-server",
        tab: "configuration"
    },
    {
        selector: "#cfg-sec-game-rules",
        title: "Game rules",
        text: "Minecraft's own game rules: Sleep percentage (how many players must sleep to skip the night), Keep inventory on death, Mob griefing, Day/night and weather cycles, Mob spawning, Phantoms, Natural regeneration, the damage toggles, and Random tick speed.",
        advance: "next",
        route: "#current-server",
        tab: "configuration"
    },
    {
        selector: "#cfg-sec-access",
        title: "Access and the server icon",
        text: "Secure access keeps the server on localhost, reachable only by you and the relay tunnel; turn it off to let players on your Wi-Fi connect directly. Just above is the server icon: upload any image and HostStick crops it to the 64x64 PNG shown in the multiplayer list. Restart the server after changing these.",
        advance: "next",
        route: "#current-server",
        tab: "configuration"
    },
    {
        selector: '[data-server-tab="players"]',
        title: "Players tab",
        text: "Click Players. This is where you whitelist who can join, promote operators and ban players or IPs.",
        advance: "click",
        route: "#current-server"
    },
    {
        selector: '[data-server-tab="mods"]',
        title: "Mods tab",
        text: "Click the Mods tab. Search Modrinth and install mods or plugins in one click — dependencies included, no manual jar files.",
        advance: "click",
        optional: true,
        route: "#current-server"
    },
    {
        selector: '[data-action="start"]',
        title: "Start the server",
        text: "Press Start. The button shows Starting while it boots, then your server is live and your friends can join.",
        advance: "click",
        route: "#current-server"
    },
    {
        selector: tourNav("/backups"),
        title: "Backups",
        text: "Back in the sidebar: Backups is where your worlds are backed up and restored automatically, and where you choose which drive to store them on. We are not going there now — just know it is there.",
        advance: "next"
    },
    {
        selector: tourNav("/schedule"),
        title: "Schedule",
        text: "Schedule is where you set tasks: a scheduled restart group (so the server clears lag while you sleep), automatic backups, and commands at set times.",
        advance: "next"
    },
    {
        selector: tourNav("/network"),
        title: "Relay",
        text: "Relay is how friends outside your Wi-Fi join. You connect this drive to a relay — run the free, open-source one yourself, or use the official one.",
        advance: "next"
    },
    {
        selector: tourNav("/plans"),
        title: "Plans",
        text: "Plans explains that HostStick is free and open source — there is nothing to buy. That is the whole tour: enjoy your server!",
        advance: "next"
    }
];

const tour = { index: 0, active: false, token: 0, guard: null };

// How many steps must be behind you before ← Back appears: the opening
// "start here" steps have nothing sensible to go back to.
const TOUR_BACK_FROM = 2;

// Paints the tooltip for a step. `element` is the step's target once it is on
// screen (it decides between Next / Skip step / neither); pass null while the
// target is still being located.
function updateTourTooltip(step, element) {
    const count = $("tour-step-count");
    const title = $("tour-title");
    const text = $("tour-text");
    const next = $("tour-next");
    const back = $("tour-back");
    const skipStep = $("tour-skip-step");

    if (count) { count.textContent = "Step " + (tour.index + 1) + " of " + TOUR_STEPS.length; }
    if (title) { title.textContent = step.title; }
    if (text) { text.textContent = step.text; }

    // Forced-click steps show no forward button — the only way on is the
    // highlighted control. Only steps flagged skippable (the install) offer
    // "Skip step"; information steps offer "Next".
    const forcedClick = step.advance === "click" && element;

    if (next) {
        next.style.display = forcedClick ? "none" : "";
        next.textContent =
            (tour.index === TOUR_STEPS.length - 1) ? "Finish" : "Next \u2192";
    }

    if (skipStep) {
        skipStep.style.display = (forcedClick && step.skippable) ? "" : "none";
    }

    // The Back button needs BOTH controls: .secondary-button sets
    // display:inline-flex (so the [hidden] attribute alone does nothing), but
    // the .tour-actions [hidden] rule uses !important (so style.display alone
    // is not enough either).
    if (back) {
        const showBack = tour.index >= TOUR_BACK_FROM;
        back.hidden = !showBack;
        back.style.display = showBack ? "" : "none";
    }
}

function tourVisible(element) {
    if (!element) { return false; }
    const rect = element.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
}

// First *visible* match: the SPA keeps every page in the DOM, so a plain
// querySelector can return a hidden copy (zero-sized) and the step then looks
// stuck even though the real control is on screen.
function tourStepElement(step) {
    if (!step || !step.selector) { return null; }

    const matches = document.querySelectorAll(step.selector);
    let first = null;

    for (let i = 0; i < matches.length; i++) {
        if (!first) { first = matches[i]; }
        if (tourVisible(matches[i])) { return matches[i]; }
    }

    return first;
}

function tourRouteFor(step) {
    if (step.route === "#current-server") {
        return state.currentServer
            ? "/servers/" + encodeURIComponent(state.currentServer)
            : "/servers";
    }
    return step.route || null;
}

// Put the panel back into the state the current step expects (page + tab).
// Called before rendering a step and periodically, so wandering off can never
// strand the tour on the wrong screen.
function tourForceState(step) {
    if (!step) { return false; }

    const route = tourRouteFor(step);

    if (route && window.location.pathname !== route) {
        navigate(route);
        return true;
    }

    if (step.tab && state.currentServer && state.currentServerTab !== step.tab) {
        state.currentServerTab = step.tab;
        renderServerDetail(state.currentServer);
        return true;
    }

    return false;
}

/* ---- once-ever flag (stored on the drive; localStorage as a fallback) ---- */

async function tourSeen() {
    try {
        const prefs = await apiGet("/api/prefs");
        if (prefs && typeof prefs.tutorial_seen === "boolean") {
            return prefs.tutorial_seen;
        }
    } catch (error) { /* fall through to the legacy flag */ }

    try { return window.localStorage.getItem(TOUR_KEY) === "1"; }
    catch (error) { return true; }
}

function markTourSeen() {
    try { window.localStorage.setItem(TOUR_KEY, "1"); } catch (error) { /* ignore */ }
    try { apiPost("/api/prefs", { tutorial_seen: true }).catch(function () {}); } catch (error) { /* ignore */ }
}

async function resetTourSeen() {
    try { window.localStorage.removeItem(TOUR_KEY); } catch (error) { /* ignore */ }
    try { await apiPost("/api/prefs", { tutorial_seen: false }); } catch (error) { /* ignore */ }
}

function showWelcome(show) {
    const backdrop = $("welcome-backdrop");
    if (backdrop) { backdrop.classList.toggle("hidden", !show); }
}

async function maybeShowWelcome() {
    let forced = null;
    try { forced = new URLSearchParams(window.location.search).get("tour"); }
    catch (error) { /* ignore */ }

    if (forced === "reset") {
        await resetTourSeen();
        showWelcome(true);
        return;
    }

    if (forced === "1") { showWelcome(true); return; }

    if (await tourSeen()) { return; }

    showWelcome(true);
}

/* ---- scroll lock: the user cannot scroll while the tour is open, so the
   spotlight can never drift; the engine scrolls to the target itself. ---- */

function tourBlockScroll(event) {
    if (tour.active) { event.preventDefault(); }
}

function setTourScrollLock(lock) {
    document.body.classList.toggle("tour-active", !!lock);

    const options = { passive: false, capture: true };

    if (lock) {
        window.addEventListener("wheel", tourBlockScroll, options);
        window.addEventListener("touchmove", tourBlockScroll, options);
    } else {
        window.removeEventListener("wheel", tourBlockScroll, options);
        window.removeEventListener("touchmove", tourBlockScroll, options);
    }
}

/* ---- positioning (no CSS transitions: it lands instantly) ---- */

function positionTour(element) {
    const spotlight = $("tour-spotlight");
    const tooltip = $("tour-tooltip");
    if (!spotlight || !tooltip) { return; }

    if (element) {
        const pad = 8;
        const rect = element.getBoundingClientRect();

        spotlight.style.display = "";
        spotlight.style.top = Math.max(2, rect.top - pad) + "px";
        spotlight.style.left = Math.max(2, rect.left - pad) + "px";
        spotlight.style.width = (rect.width + pad * 2) + "px";
        spotlight.style.height = (rect.height + pad * 2) + "px";

        const tooltipHeight = tooltip.offsetHeight || 210;
        const tooltipWidth = tooltip.offsetWidth || 340;
        const below = rect.bottom + 18;
        const placeBelow = (below + tooltipHeight) < (window.innerHeight - 10);

        tooltip.style.transform = "";
        tooltip.style.top = (placeBelow
            ? below
            : Math.max(12, rect.top - tooltipHeight - 18)) + "px";

        let left = rect.left + rect.width / 2 - tooltipWidth / 2;
        left = Math.max(12, Math.min(left, window.innerWidth - tooltipWidth - 12));
        tooltip.style.left = left + "px";
    } else {
        spotlight.style.display = "none";
        tooltip.style.transform = "translate(-50%, -50%)";
        tooltip.style.top = "50%";
        tooltip.style.left = "50%";
    }
}

/* ---- render one step ---- */

async function renderTourStep() {
    if (!tour.active) { return; }

    const token = ++tour.token;
    const step = TOUR_STEPS[tour.index];

    if (!step) {
        endTour("That is the whole tour — enjoy your server!");
        return;
    }

    // Paint this step's text straight away: a step still locating its target
    // (or one about to be skipped) must never look like a stall on the previous
    // step — that is what made the Players step look stuck.
    updateTourTooltip(step, null);

    // Make sure we are on the right page/tab before hunting for the target.
    if (tourForceState(step)) {
        await wait(300);
        if (tour.token !== token) { return; }
    }

    let element = null;

    // Optional steps (e.g. the Mods tab on software with no mod support) get a
    // short grace period only, so the tour never appears to hang.
    const maxAttempts = step.optional ? 8 : 60;

    for (let attempt = 0; attempt < maxAttempts; attempt++) {
        if (!tour.active || token !== tour.token) { return; }

        element = tourStepElement(step);
        if (tourVisible(element)) { break; }

        // Keep nudging the panel back into place while we wait.
        if (attempt % 4 === 3) { tourForceState(step); }

        await wait(150);
    }

    if (!tour.active || token !== tour.token) { return; }

    if (!tourVisible(element)) {
        if (step.optional) {
            tour.index++;
            renderTourStep();
            return;
        }
        element = null;
    }

    if (element) {
        try {
            element.scrollIntoView({ block: "center", inline: "center", behavior: "auto" });
        } catch (error) { /* older browsers — ignore */ }

        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));

        if (!tour.active || token !== tour.token) { return; }

        element = tourStepElement(step);
    }

    updateTourTooltip(step, element);

    positionTour(element);
}

/* ---- input guard: everything except the target and the tooltip is dead ---- */

function tourInsideTooltip(event) {
    const tooltip = $("tour-tooltip");
    return Boolean(tooltip && tooltip.contains(event.target));
}

function tourInsideTarget(event) {
    const step = TOUR_STEPS[tour.index];
    if (!step) { return false; }
    const target = tourStepElement(step);
    if (!target) { return false; }
    if (target === event.target || target.contains(event.target)) { return true; }
    // The click may land on a visible copy while tourStepElement returned a
    // hidden one; accept any visible match too.
    const matches = document.querySelectorAll(step.selector);
    for (let i = 0; i < matches.length; i++) {
        const el = matches[i];
        if ((el === event.target || el.contains(event.target)) && tourVisible(el)) {
            return true;
        }
    }
    return false;
}

function tourClickGuard(event) {
    if (!tour.active) { return; }
    if (tourInsideTooltip(event)) { return; }

    const step = TOUR_STEPS[tour.index];
    if (!step) { return; }

    if (tourInsideTarget(event)) {
        if (step.advance === "click") {
            const at = tour.index;
            window.setTimeout(function () {
                if (!tour.active || tour.index !== at) { return; }
                tour.index++;
                renderTourStep();
            }, 220);
        }
        return;
    }

    // No target on this step: leave the page alone so the user can still use
    // the tooltip buttons rather than feeling stuck.
    if (!tourStepElement(step)) { return; }

    event.preventDefault();
    event.stopPropagation();
    if (event.stopImmediatePropagation) { event.stopImmediatePropagation(); }
}

function tourBlockPointer(event) {
    if (!tour.active) { return; }
    if (tourInsideTooltip(event) || tourInsideTarget(event)) { return; }
    const step = TOUR_STEPS[tour.index];
    if (step && tourStepElement(step)) {
        event.preventDefault();
        event.stopPropagation();
    }
}

function tourGuardTick() {
    if (!tour.active) { return; }
    const step = TOUR_STEPS[tour.index];
    if (!step) { return; }

    // If the user used the browser Back button (or anything else) to leave the
    // step's page while the tooltip is up, put them straight back.
    if (tourVisible(tourStepElement(step))) { return; }
    tourForceState(step);
}

/* ---- start / end ---- */

function startTour() {
    tour.index = 0;
    tour.token = 0;
    tour.active = true;

    showWelcome(false);
    markTourSeen();

    const layer = $("tour-layer");
    if (layer) { layer.classList.remove("hidden"); }

    setTourScrollLock(true);

    document.addEventListener("click", tourClickGuard, true);
    document.addEventListener("mousedown", tourBlockPointer, true);
    document.addEventListener("contextmenu", tourBlockPointer, true);

    window.clearInterval(tour.guard);
    tour.guard = window.setInterval(tourGuardTick, 500);

    toast("HostStick", "Let's set up your first server.");

    renderTourStep();
}

function endTour(message) {
    tour.active = false;
    tour.token++;

    const layer = $("tour-layer");
    if (layer) { layer.classList.add("hidden"); }

    setTourScrollLock(false);

    document.removeEventListener("click", tourClickGuard, true);
    document.removeEventListener("mousedown", tourBlockPointer, true);
    document.removeEventListener("contextmenu", tourBlockPointer, true);

    window.clearInterval(tour.guard);
    tour.guard = null;

    markTourSeen();

    if (message) { toast("HostStick", message); }
}

window.addEventListener("resize", function () {
    if (!tour.active) { return; }
    const step = TOUR_STEPS[tour.index];
    if (step) { positionTour(tourStepElement(step)); }
});

window.addEventListener("popstate", function () {
    tourGuardTick();
});

$("welcome-start")?.addEventListener("click", function () {
    startTour();
});

$("welcome-skip")?.addEventListener("click", function () {
    markTourSeen();
    showWelcome(false);
});

$("tour-skip")?.addEventListener("click", function () {
    endTour("Tutorial skipped — you can replay it any time.");
});

$("tour-next")?.addEventListener("click", function () {
    tour.index++;
    renderTourStep();
});

$("tour-back")?.addEventListener("click", function () {
    if (tour.index > 0) {
        tour.index--;
        renderTourStep();
    }
});

$("tour-skip-step")?.addEventListener("click", function () {
    tour.index++;
    renderTourStep();
});

/* ---- developer replay: Ctrl+Alt+Shift+T, or ?tour=1 / ?tour=reset ---- */

document.addEventListener("keydown", function (event) {
    if (!event.ctrlKey || !event.altKey || !event.shiftKey) { return; }
    if (String(event.key || "").toLowerCase() !== "t") { return; }

    event.preventDefault();

    resetTourSeen().then(function () {
        showWelcome(false);
        startTour();
    });
});

window.addEventListener("load", function () {
    window.setTimeout(maybeShowWelcome, 400);
});


/* ============================================================
   RENAME SERVER  (2026-12-15)
   ============================================================ */

function openRenameDialog(name) {
    if (!name) { return; }

    const existing = $("rename-modal");
    if (existing) { existing.remove(); }

    const backdrop = document.createElement("div");
    backdrop.id = "rename-modal";
    backdrop.className = "modal-backdrop";
    backdrop.innerHTML =
        '<div class="modal">' +
        '<div class="modal-header"><div><span class="eyebrow">SERVER MANAGER</span>' +
        '<h2>Rename server</h2></div>' +
        '<button class="icon-button" type="button" data-rename-cancel aria-label="Close">\u00d7</button></div>' +
        '<form id="rename-form">' +
        '<label class="form-field"><span>New name</span>' +
        '<input id="rename-input" type="text" maxlength="64" required value="' + escapeHtml(name) + '">' +
        '<small>Letters, numbers, dots, dashes and underscores. The server must be stopped.</small></label>' +
        '<div class="form-error hidden" id="rename-error"></div>' +
        '<div class="modal-actions">' +
        '<button type="button" class="secondary-button" data-rename-cancel>Cancel</button>' +
        '<button type="submit" class="primary-button" id="rename-submit">Rename</button>' +
        '</div></form></div>';

    document.body.appendChild(backdrop);

    const input = $("rename-input");
    if (input) { input.focus(); input.select(); }

    backdrop.addEventListener("click", function (event) {
        if (event.target === backdrop || event.target.closest("[data-rename-cancel]")) {
            backdrop.remove();
        }
    });

    $("rename-form").addEventListener("submit", async function (event) {
        event.preventDefault();

        const value = ($("rename-input").value || "").trim();
        if (!value || value === name) { backdrop.remove(); return; }

        const submit = $("rename-submit");
        setButtonBusy(submit, "Renaming\u2026");

        try {
            const result = await apiPost(
                `/api/servers/${encodeURIComponent(name)}/rename`,
                { name: value }
            );

            const finalName = (result && result.name) || value;

            backdrop.remove();
            toast("Server renamed", `\u201c${name}\u201d is now \u201c${finalName}\u201d.`);

            state.currentServer = finalName;
            await loadServers();
            navigate(`/servers/${encodeURIComponent(finalName)}`);
            renderServerDetail(finalName);
        } catch (error) {
            clearButtonBusy(submit);

            const box = $("rename-error");
            if (box) {
                box.textContent = errText(error);
                box.classList.remove("hidden");
            }
        }
    });
}


document.addEventListener("click", function (event) {
    const button = event.target.closest("[data-rename-server]");
    if (!button) { return; }
    event.preventDefault();
    openRenameDialog(button.dataset.renameServer);
});
