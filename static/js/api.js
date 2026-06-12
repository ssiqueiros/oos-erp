// Wrapper de fetch para consumir la API DRF con CSRF.
// Uso desde JS de pantalla:
//   import { apiGet, apiPost, apiPatch, apiDelete, ApiError } from '../api.js';

export class ApiError extends Error {
    constructor(message, { status = 0, body = null, url = "" } = {}) {
        super(message);
        this.name = "ApiError";
        this.status = status;
        this.body = body;
        this.url = url;
    }
}

function getCsrfToken() {
    const el = document.querySelector('[name=csrfmiddlewaretoken]');
    if (el) return el.value;
    const match = document.cookie.match(/csrftoken=([^;]+)/);
    return match ? match[1] : '';
}

async function parseResponse(response, method, url) {
    if (response.ok) {
        if (response.status === 204) return null;
        return response.json();
    }
    let body = null;
    try {
        body = await response.json();
    } catch (_) {
        // sin JSON parseable
    }
    const summary = body && typeof body === "object"
        ? (body.detail || Object.values(body).flat().join(" ") || response.statusText)
        : response.statusText;
    throw new ApiError(`${method} ${url}: ${summary}`, {
        status: response.status,
        body,
        url,
    });
}

export async function apiGet(url) {
    const response = await fetch(url, {
        credentials: 'same-origin',
        headers: { 'Accept': 'application/json' },
    });
    return parseResponse(response, "GET", url);
}

export async function apiPost(url, body) {
    const response = await fetch(url, {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
            'X-CSRFToken': getCsrfToken(),
        },
        body: JSON.stringify(body),
    });
    return parseResponse(response, "POST", url);
}

export async function apiPatch(url, body) {
    const response = await fetch(url, {
        method: 'PATCH',
        credentials: 'same-origin',
        headers: {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
            'X-CSRFToken': getCsrfToken(),
        },
        body: JSON.stringify(body),
    });
    return parseResponse(response, "PATCH", url);
}

export async function apiDelete(url) {
    const response = await fetch(url, {
        method: 'DELETE',
        credentials: 'same-origin',
        headers: {
            'X-CSRFToken': getCsrfToken(),
        },
    });
    return parseResponse(response, "DELETE", url);
}
