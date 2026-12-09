/* Shared form intake for Travis Vought's sites.
 * Sends a form to the "Website submissions (all sites)" Wix form on vethomeguard.org,
 * so entries land in the Wix Forms dashboard and the owner gets Wix's email alert,
 * instead of opening the visitor's email app. Master copy: ops/forms/site-forms.js
 * in the project folder; each site keeps an identical copy.
 *
 * SiteForms.send({type, fields, name, email, phone, organization, place, website, details})
 *   type:   which form, e.g. "Afromaps: add a listing"
 *   fields: every field as [label, value] pairs, in order (all of them are kept)
 * Returns a Promise that resolves on success and rejects on any failure, so the page
 * can fall back to email. The client ID is a public identifier (anonymous visitor only).
 */
(function () {
  'use strict';
  var API = 'https://www.wixapis.com';
  var CLIENT = '1f352b34-22e5-4b00-81b1-662f43a98478';
  var FORM = '57b300cd-2173-441f-8598-021da58b4f87';
  var MAX = { form_type: 200, source_site: 200, page_url: 500, name: 300, organization: 300, email: 300,
    phone: 100, place: 300, website: 1000, details: 5000, all_fields: 10000 };
  var KEY = 'siteforms-token';

  function post(path, body, token) {
    var h = { 'Content-Type': 'application/json' };
    if (token) h.Authorization = token;
    return fetch(API + path, { method: 'POST', headers: h, body: JSON.stringify(body), credentials: 'omit' })
      .then(function (r) {
        if (!r.ok) throw new Error('Form service answered ' + r.status);
        return r.json();
      });
  }

  function token() {
    try {
      var t = JSON.parse(sessionStorage.getItem(KEY) || 'null');
      if (t && t.until > Date.now()) return Promise.resolve(t.value);
    } catch (e) { /* storage off: mint a fresh one */ }
    return post('/oauth2/token', { clientId: CLIENT, grantType: 'anonymous' }).then(function (j) {
      if (!j.access_token) throw new Error('No visitor token');
      try {
        sessionStorage.setItem(KEY, JSON.stringify({ value: j.access_token,
          until: Date.now() + Math.max(60, (j.expires_in || 3600) - 300) * 1000 }));
      } catch (e) { /* fine */ }
      return j.access_token;
    });
  }

  function clip(k, v) {
    v = String(v == null ? '' : v).trim();
    return v.length > MAX[k] ? v.slice(0, MAX[k] - 1) + '…' : v;
  }

  function send(o) {
    var fields = (o.fields || []).filter(function (p) { return p && String(p[1] || '').trim(); });
    var all = fields.map(function (p) { return p[0] + ': ' + String(p[1]).trim(); }).join('\n');
    var s = { form_type: o.type, source_site: location.hostname || 'unknown',
      page_url: location.href.split('#')[0].split('?')[0], all_fields: all };
    ['name', 'email', 'phone', 'organization', 'place', 'website', 'details'].forEach(function (k) {
      if (o[k] && String(o[k]).trim()) s[k] = o[k];
    });
    Object.keys(s).forEach(function (k) { s[k] = clip(k, s[k]); if (!s[k]) delete s[k]; });
    if (!s.form_type) return Promise.reject(new Error('Missing form type'));
    if (!window.fetch) return Promise.reject(new Error('Old browser'));
    return token().then(function (t) {
      return post('/form-submission-service/v4/submissions', { submission: { formId: FORM, submissions: s } }, t)
        .catch(function () {
          try { sessionStorage.removeItem(KEY); } catch (e) { /* fine */ }
          return token().then(function (t2) {
            return post('/form-submission-service/v4/submissions', { submission: { formId: FORM, submissions: s } }, t2);
          });
        });
    }).then(function (j) {
      if (!j || !j.submission || !j.submission.id) throw new Error('Not saved');
      return j.submission.id;
    });
  }

  /* Puts a polite status line under a form and returns a setter. */
  function status(form) {
    var el = form.querySelector('[data-form-status]');
    if (!el) {
      el = document.createElement('p');
      el.setAttribute('data-form-status', '');
      el.setAttribute('role', 'status');
      el.setAttribute('aria-live', 'polite');
      el.className = 'form-status';
      form.appendChild(el);
    }
    return function (text) { el.textContent = text; };
  }

  window.SiteForms = { send: send, status: status };
})();
