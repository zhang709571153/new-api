export const meta = {
  apiVersion: 1,
  key: "realyu-video",
  name: "RealYu Video",
  icon: "Sora.Color",
  description: {
    en: "Multi-vendor video generation (text, image, and remix)",
    zh: "多上游视频生成（支持文生视频、图生视频与重混）",
  },
  version: "1.4.0",
  author: { name: "QuantumNous" },
  models: [
    "happywan",
    "happywan-prime",
    "wan3.0-video",
    "wan3.0-video-prime",
    "seedance-2.5",
    "seedance-2.5-flash",
    "seedance-2.0",
    "seedance-2.0-fast",
    "seedance-2.0-mini",
    "MiniMax-H3",
    "kling-v4.0",
    "grok-imagine-video-1.5",
    "magi-2",
    "pixverse-v7",
    "gemini-omni-1.2-flash",
  ],
  fetchMode: "per_task",
  // A New API gateway serves /v1/videos as a host protocol, so no URL changes.
  upstreams: ["vendor", "new_api"],
  usageSchema: {
    seconds: {
      type: "number",
      unit: "second",
      description: { en: "Video generation unit price", zh: "视频生成单价" },
    },
    resolution: {
      enum: ["360p", "480p", "720p", "768p", "1080p", "2k", "4k"],
      enumLabels: {
        "360p": { en: "360p", zh: "360p" },
        "480p": { en: "480p", zh: "480p" },
        "720p": { en: "720p", zh: "720p" },
        "768p": { en: "768p", zh: "768p" },
        "1080p": { en: "1080p", zh: "1080p" },
        "2k": { en: "2K", zh: "2K" },
        "4k": { en: "4K", zh: "4K" },
      },
      description: { en: "Output video resolution", zh: "输出视频分辨率" },
    },
    size: {
      enum: ["720x1280", "1280x720", "1792x1024", "1024x1792"],
      enumLabels: {
        "720x1280": { en: "720x1280", zh: "720x1280" },
        "1280x720": { en: "1280x720", zh: "1280x720" },
        "1792x1024": { en: "1792x1024", zh: "1792x1024" },
        "1024x1792": { en: "1024x1792", zh: "1024x1792" },
      },
      description: { en: "Output video dimensions", zh: "输出视频尺寸" },
    },
  },
  protocols: [{ name: "openai_responses", supports: ["stream", "sync", "background"] }, "openai_video"],
};

const ALLOWED_SIZES = ["720x1280", "1280x720", "1792x1024", "1024x1792"];

function trimmed(value) {
  return String(value || "").trim();
}

function viaGateway(ctx) {
  return Boolean(ctx && ctx.upstream && ctx.upstream.kind === "new_api");
}

function gatewayArtifactRequest(ctx) {
  return {
    url: ctx.baseUrl + "/v1/tasks/" + encodeURIComponent(ctx.upstreamTaskId) + "/artifacts/video/content",
    method: ctx.clientRequest.method,
    headers: { Authorization: "Bearer " + ctx.apiKey },
  };
}

// Per-channel resolution SKU dispatch and body normalization are configured via
// channel `model_mapping` expressions in the database (for example:
// `"480=sku-480p|720=sku-720p|1080=sku-1080p|default=sku-720p;duration=string"`
// or `"model-{resolution}"`), keeping `meta.models` and source code 100% free
// of upstream supplier hostnames or private SKU aliases.
function parseUpstreamMappingSpec(rawSpec) {
  const raw = trimmed(rawSpec);
  if (!raw) return { modelExpr: "", stringifyDuration: false };
  const parts = raw.split(";");
  const modelExpr = trimmed(parts[0]);
  let stringifyDuration = false;
  for (let i = 1; i < parts.length; i++) {
    const flag = trimmed(parts[i]).toLowerCase();
    if (flag === "duration=string" || flag === "stringify_duration=1" || flag === "stringify_duration=true") {
      stringifyDuration = true;
    }
  }
  return { modelExpr: modelExpr, stringifyDuration: stringifyDuration };
}

function resolutionBucket(value) {
  const raw = trimmed(value).toLowerCase();
  if (raw === "4k" || raw === "2160p" || raw === "2160") return 2160;
  if (raw === "2k" || raw === "1440p" || raw === "1440") return 2000;
  const v = Number(value);
  if (!Number.isFinite(v) || v <= 0) return 0;
  if (v >= 2000) return v >= 2100 ? 2160 : 2000;
  if (v >= 1000) return 1080;
  if (v >= 760) return 768;
  if (v >= 700) return 720;
  if (v >= 460) return 480;
  if (v >= 340) return 360;
  return v;
}

function requestResolution(req) {
  const explicit = trimmed((req && (req.resolution || req.resolution_tier || req.quality)) || "");
  if (explicit) {
    const low = explicit.toLowerCase();
    if (low === "4k") return 2160;
    if (low === "2k") return 2000;
    const m = low.match(/(\d{3,4})/);
    if (m) return resolutionBucket(m[1]);
  }
  const size = trimmed(req && req.size);
  const m = size.match(/^(\d+)\s*[x*]\s*(\d+)$/);
  if (m) return resolutionBucket(Math.min(Number(m[1]), Number(m[2])));
  return 0;
}

function canonicalUsageResolution(model, req) {
  const lowerModel = trimmed(model).toLowerCase();
  const bucket = requestResolution(req || {});
  if (bucket >= 2160) return "4k";
  if (bucket >= 2000) return "2k";
  if (bucket >= 1000) return "1080p";
  if (bucket === 768) return "768p";
  if (bucket >= 700) return lowerModel === "minimax-h3" ? "768p" : "720p";
  if (bucket >= 460) return "480p";
  if (bucket >= 340) return "360p";
  if (lowerModel === "minimax-h3") return "768p";
  if (lowerModel === "magi-2") return "1080p";
  return "720p";
}

function canonicalUsageSize(req) {
  const size = trimmed(req && req.size);
  if (ALLOWED_SIZES.includes(size)) return size;
  const m = size.match(/^(\d+)\s*[x*]\s*(\d+)$/);
  if (m && Number(m[1]) > Number(m[2])) return "1280x720";
  return "720x1280";
}

function upstreamResolution(req) {
  const bucket = requestResolution(req);
  if (!bucket) return null;
  if (bucket >= 2160) return "4k";
  if (bucket >= 2000) return "2k";
  if (bucket >= 1000) return "1080p";
  if (bucket === 768) return "768p";
  if (bucket >= 700) return "720p";
  if (bucket >= 460) return "480p";
  return "360p";
}

function outboundBody(ctx, req, model) {
  const body = Object.assign({}, req || {}, { model: model });
  if (body.resolution === undefined && body.resolution_tier === undefined) {
    const resolution = upstreamResolution(req || {});
    if (resolution) body.resolution = resolution;
  }
  return normalizeUpstreamBody(ctx, body);
}

// Some upstream video gateways bind seconds/duration as string rather than number;
// opt in per channel via `;duration=string` on `model_mapping`.
function normalizeUpstreamBody(ctx, body) {
  const parsed = parseUpstreamMappingSpec(ctx && ctx.upstreamModel);
  if (parsed.stringifyDuration) {
    if (body.seconds !== undefined && body.seconds !== null) body.seconds = String(body.seconds);
    if (body.duration !== undefined && body.duration !== null) body.duration = String(body.duration);
  }
  return body;
}

function upstreamModel(ctx, req) {
  const clientModel = trimmed(ctx.model || (req && req.model));
  const parsed = parseUpstreamMappingSpec(ctx && ctx.upstreamModel);
  const expr = parsed.modelExpr;
  if (!expr) return clientModel;

  if (expr.includes("=")) {
    const table = {};
    const entries = expr.split("|");
    for (let i = 0; i < entries.length; i++) {
      const pair = entries[i];
      const eq = pair.indexOf("=");
      if (eq <= 0) continue;
      const k = trimmed(pair.slice(0, eq)).toLowerCase();
      const v = trimmed(pair.slice(eq + 1));
      if (!k || !v) continue;
      if (k === "default") {
        table.default = v;
      } else {
        const b = resolutionBucket(k.replace(/p$/i, ""));
        if (b > 0) table[b] = v;
      }
    }
    const bucket = requestResolution(req || {});
    if (bucket && table[bucket]) return table[bucket];
    if (table.default) return table.default;
    return clientModel;
  }

  if (expr.includes("{resolution}")) {
    const resLabel = upstreamResolution(req || {}) || canonicalUsageResolution(clientModel, req || {});
    return expr.replace(/\{resolution\}/g, resLabel);
  }

  return expr;
}

// Kling 4.0 rejects fractional and out-of-range durations. Validate before
// quota reservation and outbound submission so a bad request never reaches a
// supplier bridge or leaves a dangling reservation.
function isKlingV4Model(model) {
  return trimmed(model).toLowerCase() === "kling-v4.0";
}

function validateKlingV4Request(model, req) {
  if (!isKlingV4Model(model) || !req || typeof req !== "object") return;
  const value = req.seconds !== undefined && req.seconds !== null ? req.seconds : req.duration;
  if (value === undefined || value === null || value === "") return;
  const seconds = Number(value);
  if (!Number.isInteger(seconds) || seconds < 3 || seconds > 30) {
    throw new Error("duration must be an integer from 3 to 30");
  }
}

function responsesInput(req) {
  const texts = [],
    images = [];
  const input = req.input;
  if (typeof input === "string") texts.push(input);
  else if (Array.isArray(input)) {
    for (const item of input) {
      if (typeof item === "string") {
        texts.push(item);
        continue;
      }
      if (!item || typeof item !== "object" || Array.isArray(item)) continue;
      const content = item.content === undefined ? [item] : Array.isArray(item.content) ? item.content : [item.content];
      for (const part of content) {
        if (typeof part === "string") {
          texts.push(part);
          continue;
        }
        if (!part || typeof part !== "object" || Array.isArray(part)) continue;
        if (["input_text", "text"].includes(part.type) && typeof part.text === "string") texts.push(part.text);
        if (["input_image", "image_url"].includes(part.type)) {
          let image = part.image_url;
          if (image && typeof image === "object") image = image.url;
          if (trimmed(image)) images.push(trimmed(image));
        }
      }
    }
  }
  return {
    prompt: texts
      .filter(function (text) {
        return trimmed(text);
      })
      .join("\n"),
    images: images,
  };
}

function responsesVideoText(ctx) {
  const artifact = ctx && ctx.artifacts && ctx.artifacts.video;
  const url = trimmed(artifact && artifact.url);
  if (!url) throw new Error("video artifact is unavailable");
  const escaped = url.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  return '<video controls src="' + escaped + '"></video>';
}

export function buildSubmitRequest(ctx) {
  const req = ctx.requestBody || {};
  if (!String(req.prompt || "").trim()) throw new Error("field prompt is required");
  validateKlingV4Request(ctx.model || req.model, req);
  const action = ctx.action === "remix" ? "remix" : ctx.action;
  const upstream = upstreamModel(ctx, req) || trimmed(req.model) || ctx.upstreamModel;
  const headers = { Authorization: "Bearer " + ctx.apiKey };
  if (action === "remix") {
    headers["Content-Type"] = "application/json";
    return {
      url: ctx.baseUrl + "/v1/videos/" + ctx.originTaskId + "/remix",
      method: "POST",
      headers,
      body: outboundBody(ctx, req, upstream),
      action,
    };
  }
  if ((ctx.files || []).length) {
    const parts = [];
    const values = outboundBody(ctx, req, upstream);
    for (const key of Object.keys(values)) {
      if (values[key] !== undefined && values[key] !== null && typeof values[key] !== "object") {
        parts.push({ name: key, value: values[key] });
      }
    }
    if (values.metadata && typeof values.metadata === "object" && !Array.isArray(values.metadata)) {
      parts.push({ name: "metadata", value: JSON.stringify(values.metadata) });
    }
    for (const file of ctx.files) parts.push({ name: file.field, fileRef: file.ref, filename: file.filename });
    return { url: ctx.baseUrl + "/v1/videos", method: "POST", headers, bodyType: "multipart", parts };
  }
  headers["Content-Type"] = "application/json";
  return { url: ctx.baseUrl + "/v1/videos", method: "POST", headers, body: outboundBody(ctx, req, upstream) };
}

export function parseSubmitResponse(ctx, resp) {
  const body = resp.body || {};
  const taskId = body.id || body.task_id;
  if (!taskId) throw new Error("task_id is empty");
  return { taskId, taskData: body };
}

export function extractUsage(ctx) {
  if (ctx.usagePurpose === "billing_ratios") return null;
  if (ctx.action === "remix") return {};
  const req = ctx.requestBody || {};
  let seconds = Number(req.seconds || req.duration || 4);
  if (!Number.isFinite(seconds) || seconds <= 0) seconds = 4;
  return {
    seconds: Math.min(seconds, 3600),
    resolution: canonicalUsageResolution(ctx.model || req.model, req),
    size: canonicalUsageSize(req),
  };
}

export function extractUsageOnComplete(task, taskResult, body) {
  const facts = {};
  const payload = body || {};
  const seconds = Number(payload.seconds || payload.duration || 0);
  if (Number.isFinite(seconds) && seconds > 0) facts.seconds = Math.min(seconds, 3600);
  const size = trimmed(payload.size);
  if (ALLOWED_SIZES.includes(size)) facts.size = size;
  if (payload.resolution || payload.resolution_tier || payload.size) {
    const modelName = (task && task.properties && task.properties.origin_model_name) || "";
    facts.resolution = canonicalUsageResolution(modelName, payload);
  }
  return facts;
}

export function buildQueryRequest(ctx) {
  return {
    url: ctx.baseUrl + "/v1/videos/" + ctx.taskId,
    method: "GET",
    headers: { Authorization: "Bearer " + ctx.apiKey },
  };
}

export function parseTaskResult(ctx, body) {
  const statuses = {
    queued: "QUEUED",
    pending: "QUEUED",
    processing: "IN_PROGRESS",
    in_progress: "IN_PROGRESS",
    completed: "SUCCESS",
    failed: "FAILURE",
    cancelled: "FAILURE",
  };
  const mapped = statuses[body.status];
  const result = { status: mapped || "UNKNOWN" };
  if (!mapped) result.reason = "unrecognized status: " + String(body.status || "");
  if (body.progress > 0 && body.progress < 100) result.progress = body.progress + "%";
  if (result.status === "FAILURE") result.reason = body.error && body.error.message ? body.error.message : "task failed";
  return result;
}

export function listArtifacts(task) {
  return task.status === "SUCCESS" ? [{ key: "video", type: "video" }] : [];
}

export function buildContentRequest(ctx) {
  if (ctx.artifactKey !== "video") throw new Error("artifact_not_found");
  // Resellers that return a signed object-storage URL without a /content route
  // are proxied server-side so downstream clients never see upstream hosts.
  const data = ctx.data && typeof ctx.data === "object" ? ctx.data : {};
  const metadata = data.metadata && typeof data.metadata === "object" ? data.metadata : {};
  const direct = trimmed(data.url || data.result_url || metadata.url);
  if (direct) {
    // A New API upstream already owns the artifact. Use its native artifact
    // route so this gateway never applies a second SSRF policy to the
    // upstream's signed object-storage URL.
    if (viaGateway(ctx)) return gatewayArtifactRequest(ctx);
    return { url: direct, method: ctx.clientRequest.method, credentialless: true };
  }
  if (viaGateway(ctx)) return gatewayArtifactRequest(ctx);
  return {
    url: ctx.baseUrl + "/v1/videos/" + encodeURIComponent(ctx.upstreamTaskId) + "/content",
    method: ctx.clientRequest.method,
    headers: { Authorization: "Bearer " + ctx.apiKey },
  };
}

export const protocols = {
  openai_responses: {
    decodeRequest: function (ctx) {
      if (!ctx.body || ctx.body.kind !== "json") throw new Error("JSON body required");
      const req = ctx.body.value;
      if (!req || typeof req !== "object" || Array.isArray(req)) throw new Error("request body must be an object");
      const model = trimmed(ctx.model || req.model);
      if (!model) throw new Error("model is required");
      if (req.input !== undefined && typeof req.input !== "string" && !Array.isArray(req.input)) {
        throw new Error("input must be a string or array");
      }
      if (req.images !== undefined && !Array.isArray(req.images)) throw new Error("images must be an array");
      if (req.metadata !== undefined && (!req.metadata || typeof req.metadata !== "object" || Array.isArray(req.metadata))) {
        throw new Error("metadata must be an object");
      }
      const input = responsesInput(req);
      const prompt = input.prompt || trimmed(req.prompt);
      if (!prompt) throw new Error("input is required");
      const images = [];
      for (const image of [req.image, req.input_reference].concat(req.images || [], input.images)) {
        if (trimmed(image) && !images.includes(trimmed(image))) images.push(trimmed(image));
      }
      const requestBody = { model: model, prompt: prompt };
      if (images.length) requestBody.input_reference = images[0];
      if (Object.prototype.hasOwnProperty.call(req, "seconds")) requestBody.seconds = req.seconds;
      else if (Object.prototype.hasOwnProperty.call(req, "duration")) requestBody.seconds = req.duration;
      if (Object.prototype.hasOwnProperty.call(req, "size")) requestBody.size = req.size;
      if (Object.prototype.hasOwnProperty.call(req, "resolution")) requestBody.resolution = req.resolution;
      if (Object.prototype.hasOwnProperty.call(req, "resolution_tier")) requestBody.resolution_tier = req.resolution_tier;
      if (Object.prototype.hasOwnProperty.call(req, "quality")) requestBody.quality = req.quality;
      if (Object.prototype.hasOwnProperty.call(req, "metadata")) requestBody.metadata = req.metadata;
      validateKlingV4Request(model, requestBody);
      return {
        kind: "submit",
        model: model,
        action: images.length ? "image_to_video" : "text_to_video",
        requestBody: requestBody,
      };
    },
    renderEvents: function (ctx, task, previousState) {
      const status = String(task.status || "UNKNOWN").toUpperCase();
      const value = Number(String(task.progress || "").replace("%", ""));
      const progress = Number.isFinite(value) && value >= 0 && value <= 100 ? value : null;
      const state = { status: status, progress: progress };
      if (status === "SUCCESS") {
        const text = responsesVideoText(ctx);
        const events = previousState && previousState.status === status ? [] : [{ type: "output", data: text }];
        return { events: events, state: state, done: true };
      }
      if (status === "FAILURE") {
        return {
          events: [{ type: "error", code: "task_failed", message: task.fail_reason || "task failed" }],
          state: state,
          done: true,
        };
      }
      if (previousState && previousState.status === status && previousState.progress === progress) {
        return { events: [], state: state, done: false };
      }
      const event = { type: "progress", message: status.toLowerCase() };
      if (progress !== null) event.progress = progress;
      return { events: [event], state: state, done: false };
    },
    renderFinal: function (ctx, _task) {
      return {
        output: [
          {
            type: "message",
            status: "completed",
            role: "assistant",
            content: [{ type: "output_text", text: responsesVideoText(ctx), annotations: [], logprobs: [] }],
          },
        ],
      };
    },
  },
};

const legacyRenderers = {
  openai_video: function (task) {
    const statuses = {
      NOT_START: "queued",
      SUBMITTED: "queued",
      QUEUED: "queued",
      IN_PROGRESS: "in_progress",
      SUCCESS: "completed",
      FAILURE: "failed",
    };
    const output = {
      id: task.task_id,
      object: "video",
      model: (task.properties || {}).origin_model_name || "",
      status: statuses[task.status] || "unknown",
      progress: Number(String(task.progress || "0").replace("%", "")),
      created_at: Number(task.created_at || 0),
    };
    const completedAt = Number(task.finished_at || task.updated_at || 0);
    if (completedAt > 0) output.completed_at = completedAt;
    if (task.status === "FAILURE") {
      output.error = { code: "video_generation_failed", message: "The video generation task failed." };
    }
    return output;
  },
};

protocols.openai_video = {
  decodeRequest: function (ctx) {
    if (!ctx.body || (ctx.body.kind !== "json" && ctx.body.kind !== "multipart")) {
      throw new Error("JSON or multipart body required");
    }
    if (ctx.body.kind === "json") {
      if (!ctx.body.value || Array.isArray(ctx.body.value)) throw new Error("JSON object required");
      const req = ctx.body.value;
      const seconds = req.seconds === undefined ? req.duration : req.seconds;
      if (seconds !== undefined && (!Number.isFinite(Number(seconds)) || Number(seconds) <= 0 || Number(seconds) > 3600)) {
        throw new Error("seconds must be between 1 and 3600");
      }
      validateKlingV4Request(ctx.model, req);
      return {
        kind: "submit",
        model: ctx.model,
        action: req.input_reference || req.image ? "image_to_video" : "text_to_video",
        requestBody: Object.assign({}, req, { model: ctx.model }),
      };
    }
    const first = function (name) {
      const values = (ctx.body.fields || {})[name] || [];
      if (values.length > 1) throw new Error(name + " must be provided once");
      return values[0];
    };
    const req = {};
    const fields = ctx.body.fields || {};
    for (const name of Object.keys(fields)) {
      req[name] = first(name);
    }
    let hasInputReferenceFile = false;
    for (const file of ctx.body.files || []) {
      if (file.field !== "input_reference") throw new Error("unexpected file field: " + file.field);
      if (hasInputReferenceFile) throw new Error("input_reference must be provided once");
      hasInputReferenceFile = true;
    }
    if (req.metadata !== undefined) {
      let parsed;
      try {
        parsed = JSON.parse(req.metadata);
      } catch (e) {
        throw new Error("metadata must be a JSON object string");
      }
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("metadata must be a JSON object string");
      }
      req.metadata = parsed;
    }
    if (req.seconds !== undefined) req.seconds = Number(req.seconds);
    else if (req.duration !== undefined) req.seconds = Number(req.duration);
    const seconds = req.seconds === undefined ? req.duration : req.seconds;
    if (seconds !== undefined && (!Number.isFinite(Number(seconds)) || Number(seconds) <= 0 || Number(seconds) > 3600)) {
      throw new Error("seconds must be between 1 and 3600");
    }
    validateKlingV4Request(ctx.model, req);
    return {
      kind: "submit",
      model: ctx.model,
      action: hasInputReferenceFile || req.input_reference || req.image ? "image_to_video" : "text_to_video",
      requestBody: Object.assign({}, req, { model: ctx.model }),
    };
  },
  render: function (_ctx, task) {
    // Never echo task.data: it holds vendor signed URLs, upstream model aliases
    // and internal cost. Bytes are served via the gateway's own content route.
    return legacyRenderers.openai_video(task);
  },
};
