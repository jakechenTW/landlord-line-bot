var __create = Object.create;
var __defProp = Object.defineProperty;
var __getOwnPropDesc = Object.getOwnPropertyDescriptor;
var __getOwnPropNames = Object.getOwnPropertyNames;
var __getProtoOf = Object.getPrototypeOf;
var __hasOwnProp = Object.prototype.hasOwnProperty;
var __commonJS = (cb, mod) => function __require() {
  return mod || (0, cb[__getOwnPropNames(cb)[0]])((mod = { exports: {} }).exports, mod), mod.exports;
};
var __copyProps = (to, from, except, desc) => {
  if (from && typeof from === "object" || typeof from === "function") {
    for (let key of __getOwnPropNames(from))
      if (!__hasOwnProp.call(to, key) && key !== except)
        __defProp(to, key, { get: () => from[key], enumerable: !(desc = __getOwnPropDesc(from, key)) || desc.enumerable });
  }
  return to;
};
var __toESM = (mod, isNodeMode, target) => (target = mod != null ? __create(__getProtoOf(mod)) : {}, __copyProps(
  // If the importer is in node compatibility mode or this is not an ESM
  // file that has been converted to a CommonJS file using a Babel-
  // compatible transform (i.e. "__esModule" has not been set), then set
  // "default" to the CommonJS "module.exports" for node compatibility.
  isNodeMode || !mod || !mod.__esModule ? __defProp(target, "default", { value: mod, enumerable: true }) : target,
  mod
));

// node_modules/tiny-sha256/index.js
var require_tiny_sha256 = __commonJS({
  "node_modules/tiny-sha256/index.js"(exports, module) {
    (function(global2, factory) {
      if (typeof define === "function" && define.amd) {
        define([], factory);
      } else if (typeof module !== "undefined" && module.exports) {
        module.exports = factory();
      } else {
        global2.sha256 = factory();
      }
    })(exports, function() {
      var sha256 = function sha2562(ascii) {
        function rightRotate(value, amount) {
          return value >>> amount | value << 32 - amount;
        }
        ;
        var mathPow = Math.pow;
        var maxWord = mathPow(2, 32);
        var lengthProperty = "length";
        var i7, j4;
        var result = "";
        var words = [];
        var asciiBitLength = ascii[lengthProperty] * 8;
        var hash = sha2562.h = sha2562.h || [];
        var k5 = sha2562.k = sha2562.k || [];
        var primeCounter = k5[lengthProperty];
        var isComposite = {};
        for (var candidate = 2; primeCounter < 64; candidate++) {
          if (!isComposite[candidate]) {
            for (i7 = 0; i7 < 313; i7 += candidate) {
              isComposite[i7] = candidate;
            }
            hash[primeCounter] = mathPow(candidate, 0.5) * maxWord | 0;
            k5[primeCounter++] = mathPow(candidate, 1 / 3) * maxWord | 0;
          }
        }
        ascii += "\x80";
        while (ascii[lengthProperty] % 64 - 56) ascii += "\0";
        for (i7 = 0; i7 < ascii[lengthProperty]; i7++) {
          j4 = ascii.charCodeAt(i7);
          if (j4 >> 8) return;
          words[i7 >> 2] |= j4 << (3 - i7) % 4 * 8;
        }
        words[words[lengthProperty]] = asciiBitLength / maxWord | 0;
        words[words[lengthProperty]] = asciiBitLength;
        for (j4 = 0; j4 < words[lengthProperty]; ) {
          var w10 = words.slice(j4, j4 += 16);
          var oldHash = hash;
          hash = hash.slice(0, 8);
          for (i7 = 0; i7 < 64; i7++) {
            var i22 = i7 + j4;
            var w15 = w10[i7 - 15], w22 = w10[i7 - 2];
            var a9 = hash[0], e11 = hash[4];
            var temp1 = hash[7] + (rightRotate(e11, 6) ^ rightRotate(e11, 11) ^ rightRotate(e11, 25)) + (e11 & hash[5] ^ ~e11 & hash[6]) + k5[i7] + (w10[i7] = i7 < 16 ? w10[i7] : w10[i7 - 16] + (rightRotate(w15, 7) ^ rightRotate(w15, 18) ^ w15 >>> 3) + w10[i7 - 7] + (rightRotate(w22, 17) ^ rightRotate(w22, 19) ^ w22 >>> 10) | 0);
            var temp2 = (rightRotate(a9, 2) ^ rightRotate(a9, 13) ^ rightRotate(a9, 22)) + (a9 & hash[1] ^ a9 & hash[2] ^ hash[1] & hash[2]);
            hash = [temp1 + temp2 | 0].concat(hash);
            hash[4] = hash[4] + temp1 | 0;
          }
          for (i7 = 0; i7 < 8; i7++) {
            hash[i7] = hash[i7] + oldHash[i7] | 0;
          }
        }
        for (i7 = 0; i7 < 8; i7++) {
          for (j4 = 3; j4 + 1; j4--) {
            var b8 = hash[i7] >> j4 * 8 & 255;
            result += (b8 < 16 ? 0 : "") + b8.toString(16);
          }
        }
        return result;
      };
      sha256.code = 'var sha256=function a(b){function c(a,b){return a>>>b|a<<32-b}for(var d,e,f=Math.pow,g=f(2,32),h="length",i="",j=[],k=8*b[h],l=a.h=a.h||[],m=a.k=a.k||[],n=m[h],o={},p=2;64>n;p++)if(!o[p]){for(d=0;313>d;d+=p)o[d]=p;l[n]=f(p,.5)*g|0,m[n++]=f(p,1/3)*g|0}for(b+="\\x80";b[h]%64-56;)b+="\\x00";for(d=0;d<b[h];d++){if(e=b.charCodeAt(d),e>>8)return;j[d>>2]|=e<<(3-d)%4*8}for(j[j[h]]=k/g|0,j[j[h]]=k,e=0;e<j[h];){var q=j.slice(e,e+=16),r=l;for(l=l.slice(0,8),d=0;64>d;d++){var s=q[d-15],t=q[d-2],u=l[0],v=l[4],w=l[7]+(c(v,6)^c(v,11)^c(v,25))+(v&l[5]^~v&l[6])+m[d]+(q[d]=16>d?q[d]:q[d-16]+(c(s,7)^c(s,18)^s>>>3)+q[d-7]+(c(t,17)^c(t,19)^t>>>10)|0),x=(c(u,2)^c(u,13)^c(u,22))+(u&l[1]^u&l[2]^l[1]&l[2]);l=[w+x|0].concat(l),l[4]=l[4]+w|0}for(d=0;8>d;d++)l[d]=l[d]+r[d]|0}for(d=0;8>d;d++)for(e=3;e+1;e--){var y=l[d]>>8*e&255;i+=(16>y?0:"")+y.toString(16)}return i};';
      return sha256;
    });
  }
});

// node_modules/whatwg-fetch/fetch.js
var g = typeof globalThis !== "undefined" && globalThis || typeof self !== "undefined" && self || // eslint-disable-next-line no-undef
typeof global !== "undefined" && global || {};
var support = {
  searchParams: "URLSearchParams" in g,
  iterable: "Symbol" in g && "iterator" in Symbol,
  blob: "FileReader" in g && "Blob" in g && (function() {
    try {
      new Blob();
      return true;
    } catch (e11) {
      return false;
    }
  })(),
  formData: "FormData" in g,
  arrayBuffer: "ArrayBuffer" in g
};
function isDataView(obj) {
  return obj && DataView.prototype.isPrototypeOf(obj);
}
if (support.arrayBuffer) {
  viewClasses = [
    "[object Int8Array]",
    "[object Uint8Array]",
    "[object Uint8ClampedArray]",
    "[object Int16Array]",
    "[object Uint16Array]",
    "[object Int32Array]",
    "[object Uint32Array]",
    "[object Float32Array]",
    "[object Float64Array]"
  ];
  isArrayBufferView = ArrayBuffer.isView || function(obj) {
    return obj && viewClasses.indexOf(Object.prototype.toString.call(obj)) > -1;
  };
}
var viewClasses;
var isArrayBufferView;
function normalizeName(name) {
  if (typeof name !== "string") {
    name = String(name);
  }
  if (/[^a-z0-9\-#$%&'*+.^_`|~!]/i.test(name) || name === "") {
    throw new TypeError('Invalid character in header field name: "' + name + '"');
  }
  return name.toLowerCase();
}
function normalizeValue(value) {
  if (typeof value !== "string") {
    value = String(value);
  }
  return value;
}
function iteratorFor(items) {
  var iterator = {
    next: function() {
      var value = items.shift();
      return { done: value === void 0, value };
    }
  };
  if (support.iterable) {
    iterator[Symbol.iterator] = function() {
      return iterator;
    };
  }
  return iterator;
}
function Headers(headers) {
  this.map = {};
  if (headers instanceof Headers) {
    headers.forEach(function(value, name) {
      this.append(name, value);
    }, this);
  } else if (Array.isArray(headers)) {
    headers.forEach(function(header) {
      if (header.length != 2) {
        throw new TypeError("Headers constructor: expected name/value pair to be length 2, found" + header.length);
      }
      this.append(header[0], header[1]);
    }, this);
  } else if (headers) {
    Object.getOwnPropertyNames(headers).forEach(function(name) {
      this.append(name, headers[name]);
    }, this);
  }
}
Headers.prototype.append = function(name, value) {
  name = normalizeName(name);
  value = normalizeValue(value);
  var oldValue = this.map[name];
  this.map[name] = oldValue ? oldValue + ", " + value : value;
};
Headers.prototype["delete"] = function(name) {
  delete this.map[normalizeName(name)];
};
Headers.prototype.get = function(name) {
  name = normalizeName(name);
  return this.has(name) ? this.map[name] : null;
};
Headers.prototype.has = function(name) {
  return this.map.hasOwnProperty(normalizeName(name));
};
Headers.prototype.set = function(name, value) {
  this.map[normalizeName(name)] = normalizeValue(value);
};
Headers.prototype.forEach = function(callback, thisArg) {
  for (var name in this.map) {
    if (this.map.hasOwnProperty(name)) {
      callback.call(thisArg, this.map[name], name, this);
    }
  }
};
Headers.prototype.keys = function() {
  var items = [];
  this.forEach(function(value, name) {
    items.push(name);
  });
  return iteratorFor(items);
};
Headers.prototype.values = function() {
  var items = [];
  this.forEach(function(value) {
    items.push(value);
  });
  return iteratorFor(items);
};
Headers.prototype.entries = function() {
  var items = [];
  this.forEach(function(value, name) {
    items.push([name, value]);
  });
  return iteratorFor(items);
};
if (support.iterable) {
  Headers.prototype[Symbol.iterator] = Headers.prototype.entries;
}
function consumed(body) {
  if (body._noBody) return;
  if (body.bodyUsed) {
    return Promise.reject(new TypeError("Already read"));
  }
  body.bodyUsed = true;
}
function fileReaderReady(reader) {
  return new Promise(function(resolve, reject) {
    reader.onload = function() {
      resolve(reader.result);
    };
    reader.onerror = function() {
      reject(reader.error);
    };
  });
}
function readBlobAsArrayBuffer(blob) {
  var reader = new FileReader();
  var promise = fileReaderReady(reader);
  reader.readAsArrayBuffer(blob);
  return promise;
}
function readBlobAsText(blob) {
  var reader = new FileReader();
  var promise = fileReaderReady(reader);
  var match = /charset=([A-Za-z0-9_-]+)/.exec(blob.type);
  var encoding = match ? match[1] : "utf-8";
  reader.readAsText(blob, encoding);
  return promise;
}
function readArrayBufferAsText(buf) {
  var view = new Uint8Array(buf);
  var chars = new Array(view.length);
  for (var i7 = 0; i7 < view.length; i7++) {
    chars[i7] = String.fromCharCode(view[i7]);
  }
  return chars.join("");
}
function bufferClone(buf) {
  if (buf.slice) {
    return buf.slice(0);
  } else {
    var view = new Uint8Array(buf.byteLength);
    view.set(new Uint8Array(buf));
    return view.buffer;
  }
}
function Body() {
  this.bodyUsed = false;
  this._initBody = function(body) {
    this.bodyUsed = this.bodyUsed;
    this._bodyInit = body;
    if (!body) {
      this._noBody = true;
      this._bodyText = "";
    } else if (typeof body === "string") {
      this._bodyText = body;
    } else if (support.blob && Blob.prototype.isPrototypeOf(body)) {
      this._bodyBlob = body;
    } else if (support.formData && FormData.prototype.isPrototypeOf(body)) {
      this._bodyFormData = body;
    } else if (support.searchParams && URLSearchParams.prototype.isPrototypeOf(body)) {
      this._bodyText = body.toString();
    } else if (support.arrayBuffer && support.blob && isDataView(body)) {
      this._bodyArrayBuffer = bufferClone(body.buffer);
      this._bodyInit = new Blob([this._bodyArrayBuffer]);
    } else if (support.arrayBuffer && (ArrayBuffer.prototype.isPrototypeOf(body) || isArrayBufferView(body))) {
      this._bodyArrayBuffer = bufferClone(body);
    } else {
      this._bodyText = body = Object.prototype.toString.call(body);
    }
    if (!this.headers.get("content-type")) {
      if (typeof body === "string") {
        this.headers.set("content-type", "text/plain;charset=UTF-8");
      } else if (this._bodyBlob && this._bodyBlob.type) {
        this.headers.set("content-type", this._bodyBlob.type);
      } else if (support.searchParams && URLSearchParams.prototype.isPrototypeOf(body)) {
        this.headers.set("content-type", "application/x-www-form-urlencoded;charset=UTF-8");
      }
    }
  };
  if (support.blob) {
    this.blob = function() {
      var rejected = consumed(this);
      if (rejected) {
        return rejected;
      }
      if (this._bodyBlob) {
        return Promise.resolve(this._bodyBlob);
      } else if (this._bodyArrayBuffer) {
        return Promise.resolve(new Blob([this._bodyArrayBuffer]));
      } else if (this._bodyFormData) {
        throw new Error("could not read FormData body as blob");
      } else {
        return Promise.resolve(new Blob([this._bodyText]));
      }
    };
  }
  this.arrayBuffer = function() {
    if (this._bodyArrayBuffer) {
      var isConsumed = consumed(this);
      if (isConsumed) {
        return isConsumed;
      } else if (ArrayBuffer.isView(this._bodyArrayBuffer)) {
        return Promise.resolve(
          this._bodyArrayBuffer.buffer.slice(
            this._bodyArrayBuffer.byteOffset,
            this._bodyArrayBuffer.byteOffset + this._bodyArrayBuffer.byteLength
          )
        );
      } else {
        return Promise.resolve(this._bodyArrayBuffer);
      }
    } else if (support.blob) {
      return this.blob().then(readBlobAsArrayBuffer);
    } else {
      throw new Error("could not read as ArrayBuffer");
    }
  };
  this.text = function() {
    var rejected = consumed(this);
    if (rejected) {
      return rejected;
    }
    if (this._bodyBlob) {
      return readBlobAsText(this._bodyBlob);
    } else if (this._bodyArrayBuffer) {
      return Promise.resolve(readArrayBufferAsText(this._bodyArrayBuffer));
    } else if (this._bodyFormData) {
      throw new Error("could not read FormData body as text");
    } else {
      return Promise.resolve(this._bodyText);
    }
  };
  if (support.formData) {
    this.formData = function() {
      return this.text().then(decode);
    };
  }
  this.json = function() {
    return this.text().then(JSON.parse);
  };
  return this;
}
var methods = ["CONNECT", "DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT", "TRACE"];
function normalizeMethod(method) {
  var upcased = method.toUpperCase();
  return methods.indexOf(upcased) > -1 ? upcased : method;
}
function Request(input, options) {
  if (!(this instanceof Request)) {
    throw new TypeError('Please use the "new" operator, this DOM object constructor cannot be called as a function.');
  }
  options = options || {};
  var body = options.body;
  if (input instanceof Request) {
    if (input.bodyUsed) {
      throw new TypeError("Already read");
    }
    this.url = input.url;
    this.credentials = input.credentials;
    if (!options.headers) {
      this.headers = new Headers(input.headers);
    }
    this.method = input.method;
    this.mode = input.mode;
    this.signal = input.signal;
    if (!body && input._bodyInit != null) {
      body = input._bodyInit;
      input.bodyUsed = true;
    }
  } else {
    this.url = String(input);
  }
  this.credentials = options.credentials || this.credentials || "same-origin";
  if (options.headers || !this.headers) {
    this.headers = new Headers(options.headers);
  }
  this.method = normalizeMethod(options.method || this.method || "GET");
  this.mode = options.mode || this.mode || null;
  this.signal = options.signal || this.signal || (function() {
    if ("AbortController" in g) {
      var ctrl = new AbortController();
      return ctrl.signal;
    }
  })();
  this.referrer = null;
  if ((this.method === "GET" || this.method === "HEAD") && body) {
    throw new TypeError("Body not allowed for GET or HEAD requests");
  }
  this._initBody(body);
  if (this.method === "GET" || this.method === "HEAD") {
    if (options.cache === "no-store" || options.cache === "no-cache") {
      var reParamSearch = /([?&])_=[^&]*/;
      if (reParamSearch.test(this.url)) {
        this.url = this.url.replace(reParamSearch, "$1_=" + (/* @__PURE__ */ new Date()).getTime());
      } else {
        var reQueryString = /\?/;
        this.url += (reQueryString.test(this.url) ? "&" : "?") + "_=" + (/* @__PURE__ */ new Date()).getTime();
      }
    }
  }
}
Request.prototype.clone = function() {
  return new Request(this, { body: this._bodyInit });
};
function decode(body) {
  var form = new FormData();
  body.trim().split("&").forEach(function(bytes) {
    if (bytes) {
      var split = bytes.split("=");
      var name = split.shift().replace(/\+/g, " ");
      var value = split.join("=").replace(/\+/g, " ");
      form.append(decodeURIComponent(name), decodeURIComponent(value));
    }
  });
  return form;
}
function parseHeaders(rawHeaders) {
  var headers = new Headers();
  var preProcessedHeaders = rawHeaders.replace(/\r?\n[\t ]+/g, " ");
  preProcessedHeaders.split("\r").map(function(header) {
    return header.indexOf("\n") === 0 ? header.substr(1, header.length) : header;
  }).forEach(function(line) {
    var parts = line.split(":");
    var key = parts.shift().trim();
    if (key) {
      var value = parts.join(":").trim();
      try {
        headers.append(key, value);
      } catch (error) {
        console.warn("Response " + error.message);
      }
    }
  });
  return headers;
}
Body.call(Request.prototype);
function Response(bodyInit, options) {
  if (!(this instanceof Response)) {
    throw new TypeError('Please use the "new" operator, this DOM object constructor cannot be called as a function.');
  }
  if (!options) {
    options = {};
  }
  this.type = "default";
  this.status = options.status === void 0 ? 200 : options.status;
  if (this.status < 200 || this.status > 599) {
    throw new RangeError("Failed to construct 'Response': The status provided (0) is outside the range [200, 599].");
  }
  this.ok = this.status >= 200 && this.status < 300;
  this.statusText = options.statusText === void 0 ? "" : "" + options.statusText;
  this.headers = new Headers(options.headers);
  this.url = options.url || "";
  this._initBody(bodyInit);
}
Body.call(Response.prototype);
Response.prototype.clone = function() {
  return new Response(this._bodyInit, {
    status: this.status,
    statusText: this.statusText,
    headers: new Headers(this.headers),
    url: this.url
  });
};
Response.error = function() {
  var response = new Response(null, { status: 200, statusText: "" });
  response.ok = false;
  response.status = 0;
  response.type = "error";
  return response;
};
var redirectStatuses = [301, 302, 303, 307, 308];
Response.redirect = function(url, status) {
  if (redirectStatuses.indexOf(status) === -1) {
    throw new RangeError("Invalid status code");
  }
  return new Response(null, { status, headers: { location: url } });
};
var DOMException = g.DOMException;
try {
  new DOMException();
} catch (err) {
  DOMException = function(message, name) {
    this.message = message;
    this.name = name;
    var error = Error(message);
    this.stack = error.stack;
  };
  DOMException.prototype = Object.create(Error.prototype);
  DOMException.prototype.constructor = DOMException;
}
function fetch2(input, init) {
  return new Promise(function(resolve, reject) {
    var request = new Request(input, init);
    if (request.signal && request.signal.aborted) {
      return reject(new DOMException("Aborted", "AbortError"));
    }
    var xhr = new XMLHttpRequest();
    function abortXhr() {
      xhr.abort();
    }
    xhr.onload = function() {
      var options = {
        statusText: xhr.statusText,
        headers: parseHeaders(xhr.getAllResponseHeaders() || "")
      };
      if (request.url.indexOf("file://") === 0 && (xhr.status < 200 || xhr.status > 599)) {
        options.status = 200;
      } else {
        options.status = xhr.status;
      }
      options.url = "responseURL" in xhr ? xhr.responseURL : options.headers.get("X-Request-URL");
      var body = "response" in xhr ? xhr.response : xhr.responseText;
      setTimeout(function() {
        resolve(new Response(body, options));
      }, 0);
    };
    xhr.onerror = function() {
      setTimeout(function() {
        reject(new TypeError("Network request failed"));
      }, 0);
    };
    xhr.ontimeout = function() {
      setTimeout(function() {
        reject(new TypeError("Network request timed out"));
      }, 0);
    };
    xhr.onabort = function() {
      setTimeout(function() {
        reject(new DOMException("Aborted", "AbortError"));
      }, 0);
    };
    function fixUrl(url) {
      try {
        return url === "" && g.location.href ? g.location.href : url;
      } catch (e11) {
        return url;
      }
    }
    xhr.open(request.method, fixUrl(request.url), true);
    if (request.credentials === "include") {
      xhr.withCredentials = true;
    } else if (request.credentials === "omit") {
      xhr.withCredentials = false;
    }
    if ("responseType" in xhr) {
      if (support.blob) {
        xhr.responseType = "blob";
      } else if (support.arrayBuffer) {
        xhr.responseType = "arraybuffer";
      }
    }
    if (init && typeof init.headers === "object" && !(init.headers instanceof Headers || g.Headers && init.headers instanceof g.Headers)) {
      var names = [];
      Object.getOwnPropertyNames(init.headers).forEach(function(name) {
        names.push(normalizeName(name));
        xhr.setRequestHeader(name, normalizeValue(init.headers[name]));
      });
      request.headers.forEach(function(value, name) {
        if (names.indexOf(name) === -1) {
          xhr.setRequestHeader(name, value);
        }
      });
    } else {
      request.headers.forEach(function(value, name) {
        xhr.setRequestHeader(name, value);
      });
    }
    if (request.signal) {
      request.signal.addEventListener("abort", abortXhr);
      xhr.onreadystatechange = function() {
        if (xhr.readyState === 4) {
          request.signal.removeEventListener("abort", abortXhr);
        }
      };
    }
    xhr.send(typeof request._bodyInit === "undefined" ? null : request._bodyInit);
  });
}
fetch2.polyfill = true;
if (!g.fetch) {
  g.fetch = fetch2;
  g.Headers = Headers;
  g.Request = Request;
  g.Response = Response;
}

// node_modules/tslib/tslib.es6.mjs
var extendStatics = function(d12, b8) {
  extendStatics = Object.setPrototypeOf || { __proto__: [] } instanceof Array && function(d13, b9) {
    d13.__proto__ = b9;
  } || function(d13, b9) {
    for (var p13 in b9) if (Object.prototype.hasOwnProperty.call(b9, p13)) d13[p13] = b9[p13];
  };
  return extendStatics(d12, b8);
};
function __extends(d12, b8) {
  if (typeof b8 !== "function" && b8 !== null)
    throw new TypeError("Class extends value " + String(b8) + " is not a constructor or null");
  extendStatics(d12, b8);
  function __() {
    this.constructor = d12;
  }
  d12.prototype = b8 === null ? Object.create(b8) : (__.prototype = b8.prototype, new __());
}
var __assign = function() {
  __assign = Object.assign || function __assign2(t2) {
    for (var s12, i7 = 1, n6 = arguments.length; i7 < n6; i7++) {
      s12 = arguments[i7];
      for (var p13 in s12) if (Object.prototype.hasOwnProperty.call(s12, p13)) t2[p13] = s12[p13];
    }
    return t2;
  };
  return __assign.apply(this, arguments);
};
function __awaiter(thisArg, _arguments, P4, generator) {
  function adopt(value) {
    return value instanceof P4 ? value : new P4(function(resolve) {
      resolve(value);
    });
  }
  return new (P4 || (P4 = Promise))(function(resolve, reject) {
    function fulfilled(value) {
      try {
        step(generator.next(value));
      } catch (e11) {
        reject(e11);
      }
    }
    function rejected(value) {
      try {
        step(generator["throw"](value));
      } catch (e11) {
        reject(e11);
      }
    }
    function step(result) {
      result.done ? resolve(result.value) : adopt(result.value).then(fulfilled, rejected);
    }
    step((generator = generator.apply(thisArg, _arguments || [])).next());
  });
}
function __generator(thisArg, body) {
  var _6 = { label: 0, sent: function() {
    if (t2[0] & 1) throw t2[1];
    return t2[1];
  }, trys: [], ops: [] }, f13, y10, t2, g11 = Object.create((typeof Iterator === "function" ? Iterator : Object).prototype);
  return g11.next = verb(0), g11["throw"] = verb(1), g11["return"] = verb(2), typeof Symbol === "function" && (g11[Symbol.iterator] = function() {
    return this;
  }), g11;
  function verb(n6) {
    return function(v11) {
      return step([n6, v11]);
    };
  }
  function step(op) {
    if (f13) throw new TypeError("Generator is already executing.");
    while (g11 && (g11 = 0, op[0] && (_6 = 0)), _6) try {
      if (f13 = 1, y10 && (t2 = op[0] & 2 ? y10["return"] : op[0] ? y10["throw"] || ((t2 = y10["return"]) && t2.call(y10), 0) : y10.next) && !(t2 = t2.call(y10, op[1])).done) return t2;
      if (y10 = 0, t2) op = [op[0] & 2, t2.value];
      switch (op[0]) {
        case 0:
        case 1:
          t2 = op;
          break;
        case 4:
          _6.label++;
          return { value: op[1], done: false };
        case 5:
          _6.label++;
          y10 = op[1];
          op = [0];
          continue;
        case 7:
          op = _6.ops.pop();
          _6.trys.pop();
          continue;
        default:
          if (!(t2 = _6.trys, t2 = t2.length > 0 && t2[t2.length - 1]) && (op[0] === 6 || op[0] === 2)) {
            _6 = 0;
            continue;
          }
          if (op[0] === 3 && (!t2 || op[1] > t2[0] && op[1] < t2[3])) {
            _6.label = op[1];
            break;
          }
          if (op[0] === 6 && _6.label < t2[1]) {
            _6.label = t2[1];
            t2 = op;
            break;
          }
          if (t2 && _6.label < t2[2]) {
            _6.label = t2[2];
            _6.ops.push(op);
            break;
          }
          if (t2[2]) _6.ops.pop();
          _6.trys.pop();
          continue;
      }
      op = body.call(thisArg, _6);
    } catch (e11) {
      op = [6, e11];
      y10 = 0;
    } finally {
      f13 = t2 = 0;
    }
    if (op[0] & 5) throw op[1];
    return { value: op[0] ? op[1] : void 0, done: true };
  }
}
function __values(o6) {
  var s12 = typeof Symbol === "function" && Symbol.iterator, m13 = s12 && o6[s12], i7 = 0;
  if (m13) return m13.call(o6);
  if (o6 && typeof o6.length === "number") return {
    next: function() {
      if (o6 && i7 >= o6.length) o6 = void 0;
      return { value: o6 && o6[i7++], done: !o6 };
    }
  };
  throw new TypeError(s12 ? "Object is not iterable." : "Symbol.iterator is not defined.");
}
function __read(o6, n6) {
  var m13 = typeof Symbol === "function" && o6[Symbol.iterator];
  if (!m13) return o6;
  var i7 = m13.call(o6), r10, ar = [], e11;
  try {
    while ((n6 === void 0 || n6-- > 0) && !(r10 = i7.next()).done) ar.push(r10.value);
  } catch (error) {
    e11 = { error };
  } finally {
    try {
      if (r10 && !r10.done && (m13 = i7["return"])) m13.call(i7);
    } finally {
      if (e11) throw e11.error;
    }
  }
  return ar;
}
function __spreadArray(to, from, pack) {
  if (pack || arguments.length === 2) for (var i7 = 0, l15 = from.length, ar; i7 < l15; i7++) {
    if (ar || !(i7 in from)) {
      if (!ar) ar = Array.prototype.slice.call(from, 0, i7);
      ar[i7] = from[i7];
    }
  }
  return to.concat(ar || Array.prototype.slice.call(from));
}
function __makeTemplateObject(cooked, raw) {
  if (Object.defineProperty) {
    Object.defineProperty(cooked, "raw", { value: raw });
  } else {
    cooked.raw = raw;
  }
  return cooked;
}

// node_modules/@liff/logger/lib/index.es.js
var n;
!(function(o6) {
  o6[o6.DEBUG = 1] = "DEBUG", o6[o6.INFO = 2] = "INFO", o6[o6.WARN = 3] = "WARN", o6[o6.ERROR = 4] = "ERROR";
})(n || (n = {}));
var r = (function() {
  function r10(o6) {
    void 0 === o6 && (o6 = n.INFO), this.logLevel = o6, this._debug = console.debug, this._info = console.info, this._warn = console.warn, this._error = console.error;
  }
  return r10.prototype.debug = function() {
    for (var r11 = [], i7 = 0; i7 < arguments.length; i7++) r11[i7] = arguments[i7];
    this.logLevel <= n.DEBUG && (r11.unshift("[DEBUG]"), this._debug.apply(this, __spreadArray([], __read(r11), false)));
  }, r10.prototype.info = function() {
    for (var r11 = [], i7 = 0; i7 < arguments.length; i7++) r11[i7] = arguments[i7];
    this.logLevel <= n.INFO && (r11.unshift("[INFO]"), this._info.apply(this, __spreadArray([], __read(r11), false)));
  }, r10.prototype.warn = function() {
    for (var r11 = [], i7 = 0; i7 < arguments.length; i7++) r11[i7] = arguments[i7];
    this.logLevel <= n.WARN && (r11.unshift("[WARN]"), this._warn.apply(this, __spreadArray([], __read(r11), false)));
  }, r10.prototype.error = function() {
    for (var r11 = [], i7 = 0; i7 < arguments.length; i7++) r11[i7] = arguments[i7];
    this.logLevel <= n.ERROR && (r11.unshift("[ERROR]"), this._error.apply(this, __spreadArray([], __read(r11), false)));
  }, r10;
})();
var i = new r(Number("3"));

// node_modules/@liff/use/lib/index.es.js
var i2 = function(t2, e11) {
  this._driver = t2, this.liff = e11, this.hooks = this._driver.hooks, this.internalHooks = this._driver.internalHooks;
};
var r2 = function(t2, e11) {
  this._driver = t2, this.liff = e11, this.hooks = this._driver.hooks;
};
var s = (function() {
  function t2(t3, e11) {
    this.pluginCtx = new r2(t3, e11), this.moduleCtx = new i2(t3, e11);
  }
  return Object.defineProperty(t2.prototype, "pluginContext", { get: function() {
    return this.pluginCtx;
  }, enumerable: false, configurable: true }), Object.defineProperty(t2.prototype, "moduleContext", { get: function() {
    return this.moduleCtx;
  }, enumerable: false, configurable: true }), t2;
})();
var u = (function() {
  function n6() {
    this.modules = /* @__PURE__ */ new Map(), this.hooks = {}, this.internalHooks = {};
  }
  return n6.prototype.addModule = function(n7, o6) {
    this.modules.set(n7, o6), o6.hooks && (this.hooks[n7] = Object.entries(o6.hooks).reduce(function(n8, o7) {
      var i7, r10 = __read(o7, 2), s12 = r10[0], u13 = r10[1];
      return __assign(__assign({}, n8), ((i7 = {})[s12] = u13.on.bind(u13), i7));
    }, {})), "internalHooks" in o6 && o6.internalHooks && (this.internalHooks[n7] = Object.entries(o6.internalHooks).reduce(function(n8, o7) {
      var i7, r10 = __read(o7, 2), s12 = r10[0], u13 = r10[1];
      return __assign(__assign({}, n8), ((i7 = {})[s12] = u13.on.bind(u13), i7));
    }, {}));
  }, n6.prototype.hasModule = function(t2) {
    return this.modules.has(t2);
  }, n6;
})();
var a = function() {
};
var l = function(t2) {
  return t2 instanceof a;
};
var c = (function(t2) {
  function e11(e12, n6, o6) {
    var i7 = t2.call(this) || this;
    return i7.driver = e12, i7.contextHolder = n6, i7.option = o6, i7;
  }
  return __extends(e11, t2), e11.prototype.install = function() {
    return this.factory(this.driver, this.contextHolder);
  }, Object.defineProperty(e11.prototype, "name", { get: function() {
    return "use";
  }, enumerable: false, configurable: true }), Object.defineProperty(e11.prototype, "defaultOption", { get: function() {
    return { namespacePrefix: "$" };
  }, enumerable: false, configurable: true }), e11.prototype.factory = function(t3, e12) {
    var n6 = Object.assign({}, this.defaultOption, this.option).namespacePrefix;
    return function(i7, r10) {
      if (!i7 || "function" != typeof i7.install || "string" != typeof i7.name) return i.warn("To install the plugin, you need to define the `name` property and the `install` method."), this;
      var s12 = l(i7) ? i7.name : "".concat(n6).concat(i7.name);
      if (t3.hasModule(s12)) return this;
      var u13 = l(i7) ? i7.install.call(i7, e12.moduleContext, r10) : i7.install.call(i7, e12.pluginContext, r10);
      return this["".concat(s12)] ? (i.warn("There is a duplicate plugin name. `".concat(s12, "` plugin namespace will be override.")), this["".concat(s12)] = u13) : void 0 !== u13 && (this["".concat(s12)] = u13), t3.addModule(s12, i7), this;
    };
  }, e11;
})(a);

// node_modules/@liff/ready/lib/index.es.js
var e;
var n2 = new Promise(function(n6) {
  e = n6;
});

// node_modules/@liff/consts/lib/index.es.js
var e2 = "UNKNOWN";
var t = "UNAUTHORIZED";
var E = "INVALID_ARGUMENT";
var I = "INIT_FAILED";
var i3 = "FORBIDDEN";
var T = "INVALID_CONFIG";
var _ = "RATE_LIMIT_EXCEEDED";
var n3 = "INVALID_ID_TOKEN";
var N = "UNSPECIFIED";
var l2 = "CREATE_SUBWINDOW_FAILED";
var o = "EXCEPTION_IN_SUBWINDOW";
var D = "liffEvent";
var s2 = "LIFF_STORE";
var a2 = "https://liff.".concat("line.me", "/");
var c2 = "https://miniapp.".concat("line.me", "/");
var r3 = { ACCESS_TOKEN: "accessToken", ID_TOKEN: "IDToken", DECODED_ID_TOKEN: "decodedIDToken", FEATURE_TOKEN: "featureToken", LOGIN_TMP: "loginTmp", CONFIG: "config", CONTEXT: "context", EXPIRES: "expires", RAW_CONTEXT: "rawContext", CLIENT_ID: "clientId", IS_SUBSEQUENT_LIFF_APP: "isSubsequentLiffApp", MST_CHALLENGE: "mstChallenge", MSIT: "msit", MST: "mst", MST_VERIFIER: "mstVerifier", APP_DATA: "appData" };
var O = "isInClient";
var A = ["context_token", "feature_token", "access_token", "id_token", "client_id", "mst_verifier", "mst_challenge", "msit"];
var C = "liff.utm_";
var m = 5;
var S = ["liff.ref.source", "liff.ref.medium", "liff.ref.campaign", "liff.ref.term", "liff.ref.content"];
var p = "liff://subwindow";
var L = { INIT: "init", SUBMIT: "submit", CANCEL: "cancel", CLOSE: "close", ERROR: "error" };
var R = 100;
var F = 100;
var U = "liff.subwindow";
var d = "healthCheck";
var k = ["profile", "chat_message.write", "openid", "email"];

// node_modules/@liff/util/lib/index.es.js
function s3(n6) {
  return window.atob(n6.replace(/-/g, "+").replace(/_/g, "/"));
}
var d2 = { decode: s3, encode: function(n6) {
  return window.btoa(n6).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}, decodeUnicode: function(n6) {
  var r10 = s3(n6).split("").map(function(n7) {
    return "%" + ("00" + n7.charCodeAt(0).toString(16)).slice(-2);
  }).join("");
  return decodeURIComponent(r10);
} };
function p2(n6, r10) {
  if (n6 === r10) return 0;
  for (var t2 = n6.split("."), e11 = r10.split("."), o6 = Math.max(t2.length, e11.length), i7 = 0; i7 < o6; i7++) {
    t2[i7] || (t2[i7] = "0"), e11[i7] || (e11[i7] = "0");
    var a9 = parseInt(t2[i7]) - parseInt(e11[i7]);
    if (0 !== a9) return a9 > 0 ? 1 : -1;
  }
  return 0;
}
function l3(r10) {
  var t2 = r10.replace("#", "").match(/.{2}/g) || [];
  if (4 !== t2.length) return i.warn("convertArgbToRgba: Received invalid ARGB color"), "";
  var e11 = (function(n6) {
    var r11 = v(n6);
    return Math.round(r11 / 255 * 100) / 100;
  })(t2[0]), o6 = v(t2[1]), i7 = v(t2[2]), a9 = v(t2[3]);
  return "rgba(".concat(o6, ", ").concat(i7, ", ").concat(a9, ", ").concat(e11, ")");
}
function v(n6) {
  return parseInt(n6, 16);
}
function h(r10) {
  var t2 = r10.replace("#", "").match(/.{2}/g) || [];
  if (3 !== t2.length) return i.warn("convertArgbToRgba: Received invalid hex color"), "";
  var e11 = v(t2[0]), o6 = v(t2[1]), i7 = v(t2[2]);
  return "".concat(e11, ", ").concat(o6, ", ").concat(i7);
}
function g2(n6) {
  for (var r10 = n6.length, t2 = new ArrayBuffer(r10), e11 = new Uint8Array(t2), o6 = 0; o6 < r10; o6++) e11[o6] = n6.charCodeAt(o6);
  return t2;
}
var m2 = { get: function(n6) {
  var r10 = new RegExp("(?:(?:^|.*;\\s*)".concat(n6, "\\s*\\=\\s*([^;]*).*$)|^.*$"));
  return document.cookie.replace(r10, "$1");
}, set: function(r10, t2, e11) {
  var o6 = r10 + "=" + t2;
  if (e11) for (var i7 in e11) {
    var a9 = e11[i7] ? "=".concat(e11[i7]) : "";
    o6 += "; ".concat(i7).concat(a9);
  }
  i.debug("set cookie", o6), document.cookie = o6;
}, remove: function(n6, r10) {
  var t2 = "".concat(n6, "=; expires=Thu, 01 Jan 1970 00:00:00 GMT");
  if (r10) for (var e11 in r10) t2 += "; ".concat(e11, "=").concat(r10[e11]);
  document.cookie = t2;
} };
var w = /* @__PURE__ */ new Set(["400", "401", "403", "404", "429", "500"]);
var y = (function(n6) {
  function t2(r10, t3, e11) {
    var o6 = n6.call(this, t3, e11) || this;
    return o6.code = r10, o6;
  }
  return __extends(t2, n6), t2;
})(Error);
function b(n6, r10, t2) {
  return (null == t2 ? void 0 : t2.cause) && console.error("This is the cause of LiffError described below.", t2.cause), new y(n6, r10 || "", t2 || {});
}
function R2(n6) {
  var r10 = n6.match(/([^-]+)-[^-]+/);
  return r10 && r10[1];
}
function A2(n6) {
  var r10 = "";
  return n6.replace(/\r|\n/g, "").replace(/([\da-fA-F]{2}) ?/g, "0x$1 ").replace(/ +$/, "").split(" ").forEach(function(n7) {
    r10 += String.fromCharCode(parseInt(n7));
  }), window.btoa(r10);
}
var I2 = (function() {
  function n6() {
    this.map = {};
  }
  return n6.prototype.clear = function() {
    this.map = {};
  }, n6.prototype.getItem = function(n7) {
    var r10 = this.map[n7];
    return void 0 === r10 ? null : r10;
  }, n6.prototype.setItem = function(n7, r10) {
    this.map[n7] = r10;
  }, n6.prototype.removeItem = function(n7) {
    delete this.map[n7];
  }, n6.prototype.key = function(n7) {
    var r10 = Object.keys(this.map)[n7];
    return void 0 === r10 ? null : r10;
  }, Object.defineProperty(n6.prototype, "length", { get: function() {
    return Object.keys(this.map).length;
  }, enumerable: false, configurable: true }), n6;
})();
var U2;
var L2 = { parse: function(n6) {
  return n6.replace(/^\?/, "").replace(/^#\/?/, "").split(/&+/).filter(function(n7) {
    return n7.length > 0;
  }).reduce(function(n7, r10) {
    var e11 = __read(r10.split("=").map(decodeURIComponent), 2), o6 = e11[0], i7 = e11[1], a9 = n7[o6];
    return Array.isArray(a9) ? a9.push(i7) : Object.prototype.hasOwnProperty.call(n7, o6) ? n7[o6] = [a9, i7] : n7[o6] = i7, n7;
  }, {});
}, stringify: function(n6) {
  return Object.keys(n6).map(function(r10) {
    var t2 = n6[r10], e11 = function(n7) {
      return void 0 !== n7 ? "".concat(encodeURIComponent(r10), "=").concat(encodeURIComponent(n7)) : encodeURIComponent(r10);
    };
    return Array.isArray(t2) ? t2.map(function(n7) {
      return e11(n7);
    }).join("&") : e11(t2);
  }).join("&");
} };
var x = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";
function C2() {
  return window.crypto.getRandomValues(new Uint32Array(1))[0] / 4294967296;
}
function E2(n6) {
  for (var r10 = "", t2 = 0; t2 < n6; t2++) r10 += x[Math.floor(62 * C2())];
  return r10;
}
function j(n6) {
  var r10 = new URL(n6), t2 = r10.hash.slice(1).split("&").filter(function(n7) {
    return !A.some(function(r11) {
      return n7.startsWith("".concat(r11, "="));
    });
  }).join("&");
  return r10.hash = t2, r10.toString();
}
function O2(n6) {
  var r10 = new URL(n6);
  return r10.toString().replace(new RegExp(String.raw(T2 || (T2 = __makeTemplateObject(["^", ""], ["^", ""])), r10.origin)), "");
}
function S2(n6) {
  var r10 = new URL(n6);
  return Array.from(r10.searchParams.keys()).forEach(function(n7) {
    n7.startsWith(C) && r10.searchParams.delete(n7);
  }), r10.toString();
}
var k2 = function(n6) {
  var r10 = S2(j(n6));
  if (r10 !== n6) {
    var t2 = O2(r10);
    window.history.replaceState(history.state, "", t2);
  }
};
function P(n6, r10) {
  if (!n6) throw new Error("addParamsToUrl: invalid URL");
  var e11 = new URL(n6);
  return Object.entries(r10).forEach(function(n7) {
    var r11 = __read(n7, 2), o6 = r11[0], i7 = r11[1];
    e11.searchParams.set(o6, i7);
  }), e11.toString();
}
var T2;
var $ = ((U2 = {})[a2] = function() {
  var n6 = M(a2);
  return new RegExp("^".concat(n6, "(\\d+-\\w+)"));
}, U2[c2] = function() {
  var n6 = M(c2);
  return new RegExp("^".concat(n6, "((\\d+-\\w+)|(\\w+$))"));
}, U2);
function F2(n6) {
  for (var r10 in $) {
    var t2 = n6.match($[r10]());
    if (t2) return t2[1];
  }
  return null;
}
function M(n6) {
  return n6.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
function W(n6) {
  var r10 = n6.match(/^(https?:\/\/.*?)\//);
  return r10 && r10[1] || "";
}
function B(n6) {
  return n6.startsWith("line:");
}
function J(n6) {
  return void 0 === n6 && (n6 = window.navigator.userAgent), /ipad/.test(n6.toLowerCase());
}
function V(n6) {
  return void 0 === n6 && (n6 = window.navigator.userAgent), /Line\/\d+\.\d+\.\d+/.test(n6);
}
function _2(n6) {
  return void 0 === n6 && (n6 = window.navigator.userAgent), /Line\/\d+\.\d+\.\d+ LIFF/.test(n6);
}
function q(n6) {
  return void 0 === n6 && (n6 = window.navigator.userAgent), /LIFF\/SubWindow/.test(n6);
}
var z = function() {
  return "undefined" == typeof window;
};
function D2(n6, r10, t2) {
  return __awaiter(this, void 0, void 0, function() {
    var e11, o6;
    return __generator(this, function(i7) {
      switch (i7.label) {
        case 0:
          o6 = new Promise(function(n7, o7) {
            e11 = setTimeout(function() {
              null == t2 || t2.abort(), o7(new Error("Operation timed out after ".concat(r10, "ms")));
            }, r10);
          }), i7.label = 1;
        case 1:
          return i7.trys.push([1, , 3, 4]), [4, Promise.race([n6, o6])];
        case 2:
          return [2, i7.sent()];
        case 3:
          return void 0 !== e11 && clearTimeout(e11), [7];
        case 4:
          return [2];
      }
    });
  });
}

// node_modules/@liff/is-in-client/lib/index.es.js
var c3 = null;
function u2() {
  return null === c3 && (c3 = _2() || V() && /[#|&]access_token=/.test(location.hash) || "1" === sessionStorage.getItem("".concat(s2, ":").concat(O)), sessionStorage.setItem("".concat(s2, ":").concat(O), c3 ? "1" : "0")), !!c3;
}
var f = (function(n6) {
  function o6() {
    return null !== n6 && n6.apply(this, arguments) || this;
  }
  return __extends(o6, n6), Object.defineProperty(o6.prototype, "name", { get: function() {
    return "isInClient";
  }, enumerable: false, configurable: true }), o6.prototype.install = function() {
    return function() {
      return u2();
    };
  }, o6;
})(a);

// node_modules/@liff/store/lib/index.es.js
function c4() {
  var n6;
  return null !== (n6 = window.__liffConfig) && void 0 !== n6 ? n6 : {};
}
function l4(n6) {
  window.__liffConfig = n6;
}
function a3(n6, t2) {
  if (!t2) throw b(T, "liffId is necessary for liff.init()");
  var o6 = (u2() ? sessionStorage : localStorage).getItem("".concat(s2, ":").concat(t2, ":").concat(n6));
  try {
    return null === o6 ? null : JSON.parse(o6);
  } catch (f13) {
    return null;
  }
}
function p3(n6) {
  return a3(n6, c4().liffId);
}
function s4(n6, t2) {
  var o6 = c4().liffId;
  if (!o6) throw b(T, "liffId is necessary for liff.init()");
  (u2() ? sessionStorage : localStorage).setItem("".concat(s2, ":").concat(o6, ":").concat(n6), JSON.stringify(t2));
}
function E3() {
  return p3(r3.CONTEXT);
}
function I3(n6) {
  s4(r3.CONTEXT, n6);
}
var T3 = (function(t2) {
  function r10() {
    return null !== t2 && t2.apply(this, arguments) || this;
  }
  return __extends(r10, t2), Object.defineProperty(r10.prototype, "name", { get: function() {
    return "getContext";
  }, enumerable: false, configurable: true }), r10.prototype.install = function() {
    return function() {
      return E3();
    };
  }, r10;
})(a);
function y2() {
  return ((E3() || {}).d || {}).aId;
}
var g3 = (function(t2) {
  function r10() {
    return null !== t2 && t2.apply(this, arguments) || this;
  }
  return __extends(r10, t2), Object.defineProperty(r10.prototype, "name", { get: function() {
    return "getAId";
  }, enumerable: false, configurable: true }), r10.prototype.install = function() {
    return function() {
      return y2();
    };
  }, r10;
})(a);
function _3() {
  return ((E3() || {}).d || {}).autoplay || false;
}
var m3 = (function(t2) {
  function r10() {
    return null !== t2 && t2.apply(this, arguments) || this;
  }
  return __extends(r10, t2), Object.defineProperty(r10.prototype, "name", { get: function() {
    return "getIsVideoAutoPlay";
  }, enumerable: false, configurable: true }), r10.prototype.install = function() {
    return function() {
      return _3();
    };
  }, r10;
})(a);
function S3() {
  return (E3() || {}).profilePlus;
}
var d3 = (function(t2) {
  function r10() {
    return null !== t2 && t2.apply(this, arguments) || this;
  }
  return __extends(r10, t2), Object.defineProperty(r10.prototype, "name", { get: function() {
    return "getProfilePlus";
  }, enumerable: false, configurable: true }), r10.prototype.install = function() {
    return function() {
      return S3();
    };
  }, r10;
})(a);
function O3() {
  return Boolean(p3(r3.IS_SUBSEQUENT_LIFF_APP));
}
function P2(n6) {
  s4(r3.IS_SUBSEQUENT_LIFF_APP, n6);
}
function b2() {
  return p3(r3.APP_DATA);
}
function N2(n6) {
  s4(r3.APP_DATA, n6);
}
function h2() {
  return p3(r3.MST_VERIFIER);
}
function A3(n6) {
  s4(r3.MST_VERIFIER, n6);
}
function v2() {
  return p3(r3.MSIT);
}
function C3(n6) {
  s4(r3.MSIT, n6);
}
function D3() {
  return p3(r3.MST);
}
function L3(n6) {
  s4(r3.MST, n6);
}
function M2() {
  return p3(r3.MST_CHALLENGE);
}
function R3(n6) {
  s4(r3.MST_CHALLENGE, n6);
}
function j2() {
  return p3(r3.CLIENT_ID);
}
function F3(n6) {
  s4(r3.CLIENT_ID, n6);
}
function K() {
  return p3(r3.RAW_CONTEXT);
}
function w2() {
  return p3(r3.FEATURE_TOKEN);
}
function U3(n6) {
  s4(r3.FEATURE_TOKEN, n6);
}
function X() {
  return p3(r3.ID_TOKEN);
}
function G(n6) {
  s4(r3.ID_TOKEN, n6);
}
var k3 = (function(t2) {
  function r10() {
    return null !== t2 && t2.apply(this, arguments) || this;
  }
  return __extends(r10, t2), Object.defineProperty(r10.prototype, "name", { get: function() {
    return "getIDToken";
  }, enumerable: false, configurable: true }), r10.prototype.install = function() {
    return function() {
      return X();
    };
  }, r10;
})(a);
function x2() {
  return p3(r3.ACCESS_TOKEN);
}
function B2(n6) {
  s4(r3.ACCESS_TOKEN, n6);
}
var V2 = (function(t2) {
  function r10() {
    return null !== t2 && t2.apply(this, arguments) || this;
  }
  return __extends(r10, t2), Object.defineProperty(r10.prototype, "name", { get: function() {
    return "getAccessToken";
  }, enumerable: false, configurable: true }), r10.prototype.install = function() {
    return function() {
      return x2();
    };
  }, r10;
})(a);
function H(n6) {
  var t2 = c4().liffId;
  if (!t2) throw b(T, "liffId is necessary for liff.init()");
  (u2() ? sessionStorage : localStorage).removeItem("".concat(s2, ":").concat(t2, ":").concat(n6));
}
function J2() {
  return p3(r3.LOGIN_TMP);
}
function Q(n6) {
  s4(r3.LOGIN_TMP, n6);
}
function W2() {
  H(r3.LOGIN_TMP);
}
function q2(n6) {
  var t2 = c4();
  m2.set("".concat(s2, ":").concat(r3.EXPIRES, ":").concat(t2.liffId), n6.getTime(), { expires: n6.toUTCString(), path: "/", secure: null });
}
function z2() {
  var n6 = c4();
  return m2.get("".concat(s2, ":").concat(r3.EXPIRES, ":").concat(n6.liffId));
}
function Y() {
  var n6 = c4();
  m2.remove("".concat(s2, ":").concat(r3.EXPIRES, ":").concat(n6.liffId), { path: "/" });
}
function Z() {
  return p3(r3.DECODED_ID_TOKEN);
}
function $2(n6) {
  s4(r3.DECODED_ID_TOKEN, n6);
}
var nn = (function(t2) {
  function r10() {
    return null !== t2 && t2.apply(this, arguments) || this;
  }
  return __extends(r10, t2), Object.defineProperty(r10.prototype, "name", { get: function() {
    return "getDecodedIDToken";
  }, enumerable: false, configurable: true }), r10.prototype.install = function() {
    return function() {
      return Z();
    };
  }, r10;
})(a);
function tn() {
  Object.keys(r3).forEach(function(n6) {
    H(r3[n6]);
  }), Y();
}

// node_modules/@liff/is-logged-in/lib/index.es.js
function e3() {
  return !!x2();
}
var o2 = (function(r10) {
  function n6() {
    return null !== r10 && r10.apply(this, arguments) || this;
  }
  return __extends(n6, r10), Object.defineProperty(n6.prototype, "name", { get: function() {
    return "isLoggedIn";
  }, enumerable: false, configurable: true }), n6.prototype.install = function() {
    return function() {
      return e3();
    };
  }, n6;
})(a);

// node_modules/@liff/get-version/lib/index.es.js
function r4() {
  return "2.29.1";
}
var e4 = (function(n6) {
  function r10() {
    return null !== n6 && n6.apply(this, arguments) || this;
  }
  return __extends(r10, n6), Object.defineProperty(r10.prototype, "name", { get: function() {
    return "getVersion";
  }, enumerable: false, configurable: true }), r10.prototype.install = function() {
    return function() {
      return "2.29.1";
    };
  }, r10;
})(a);

// node_modules/@liff/get-line-version/lib/index.es.js
function r5() {
  var n6 = navigator.userAgent.match(/Line\/\d+(\.\d+)*/i);
  return n6 ? n6[0].slice(5) : null;
}
var e5 = (function(t2) {
  function e11() {
    return null !== t2 && t2.apply(this, arguments) || this;
  }
  return __extends(e11, t2), Object.defineProperty(e11.prototype, "name", { get: function() {
    return "getLineVersion";
  }, enumerable: false, configurable: true }), e11.prototype.install = function() {
    return function() {
      return r5();
    };
  }, e11;
})(a);

// node_modules/@liff/is-sub-window/lib/index.es.js
var a4 = (function() {
  function t2() {
  }
  return t2.prototype.invoke = function() {
    return q();
  }, t2;
})();
var l5 = (function() {
  function t2(t3) {
    this.storage = t3;
  }
  return Object.defineProperty(t2, "IN_SUB_WINDOW_KEY", { get: function() {
    return "inSubWindow";
  }, enumerable: false, configurable: true }), t2.prototype.invoke = function() {
    return new URLSearchParams(window.location.search).has(U) && this.setInSubWindow(true), !(!this.getInSubWindow() && !this.getSubWindowIdentifier());
  }, t2.prototype.getInSubWindow = function() {
    var n6 = this.storage.getItem("".concat(s2, ":").concat(this.getLiffId(), ":").concat(t2.IN_SUB_WINDOW_KEY));
    return null !== n6 && JSON.parse(n6);
  }, t2.prototype.getSubWindowIdentifier = function() {
    var t3, n6, i7 = "liff.subwindow.identifier", e11 = new URLSearchParams(window.location.search);
    return e11.get(i7) || (t3 = i7, (n6 = e11.get("liff.state")) ? new URLSearchParams(n6).get(t3) : null) || null;
  }, t2.prototype.setInSubWindow = function(n6) {
    this.storage.setItem("".concat(s2, ":").concat(this.getLiffId(), ":").concat(t2.IN_SUB_WINDOW_KEY), String(n6));
  }, t2.prototype.getLiffId = function() {
    var t3 = c4().liffId;
    if (!t3) throw b(T, "liffId is necessary for liff.init()");
    return t3;
  }, t2;
})();
var p4 = (function(n6) {
  function i7() {
    var t2 = n6.call(this) || this;
    return z() ? t2.impl = { invoke: function() {
      return false;
    } } : u2() ? t2.impl = new a4() : t2.impl = new l5(window.sessionStorage), t2;
  }
  return __extends(i7, n6), Object.defineProperty(i7.prototype, "name", { get: function() {
    return "isSubWindow";
  }, enumerable: false, configurable: true }), i7.prototype.install = function() {
    return this.impl.invoke.bind(this.impl);
  }, i7;
})(a);
var m4 = new p4();
var d4 = m4.install();

// node_modules/@liff/get-os/lib/index.es.js
var r6;
function e6() {
  if (!r6) {
    var t2 = window.navigator.userAgent.toLowerCase();
    r6 = /iphone|ipad|ipod/.test(t2) ? "ios" : /android/.test(t2) ? "android" : "web";
  }
  return r6;
}
var i4 = (function(n6) {
  function r10() {
    return n6.call(this) || this;
  }
  return __extends(r10, n6), Object.defineProperty(r10.prototype, "name", { get: function() {
    return "getOS";
  }, enumerable: false, configurable: true }), r10.prototype.install = function() {
    return function() {
      return e6();
    };
  }, r10;
})(a);

// node_modules/@liff/is-api-available/lib/index.es.js
function g4(e11) {
  var r10, i7 = E3();
  return null === (r10 = null == i7 ? void 0 : i7.availability) || void 0 === r10 ? void 0 : r10[e11];
}
function h3(e11, r10, i7) {
  var n6 = g4(e11), t2 = i7 || e11;
  if (!n6) return { available: false, error: { code: i3, message: "".concat(t2, " is not allowed in this LIFF app") } };
  var o6 = n6.minVer, c12 = n6.unsupportedFromVer, s12 = !o6 || (function(e12, r11) {
    var i8 = r5();
    return !!i8 && !(r11 && p2(i8, r11) > 0) && p2(i8, e12) >= 0;
  })(o6, c12), d12 = u2();
  return d12 && !s12 ? { available: false, error: { code: i3, message: "".concat(t2, " is unavailable in this client version.") } } : n6.permission ? d12 && s12 || r10 ? { available: true } : { available: false, error: { code: i3, message: "".concat(t2, " is not allowed in external browser") } } : { available: false, error: { code: i3, message: "".concat(t2, " is not allowed in this LIFF app") } };
}
var S4 = function() {
  return e3() ? !_2() && V() ? { available: false, error: { code: i3, message: "Subwindow is not supported in this browser" } } : d4() ? { available: false, error: { code: i3, message: "this api can be only called in parent window" } } : h3("subwindowOpen", true) : { available: false, error: { code: t, message: "Need access_token for api call, Please login first" } };
};
var w3 = ["subwindowOpen", "shareTargetPicker", "multipleLiffTransition", "scanCode", "scanCodeV2", "getAdvertisingId", "addToHomeScreen", "bluetoothLeFunction", "skipChannelVerificationScreen", "createShortcutOnHomeScreen", "internalCreateShortcutOnHomeScreen", "iap", "requestFriendship", "activityGetCallState", "activityGetRecordingState"];
var C4 = { scanCode: function() {
  return h3("scanCode");
}, getAdvertisingId: function() {
  return h3("getAdvertisingId");
}, bluetoothLeFunction: function() {
  return h3("bluetoothLeFunction");
}, shareTargetPicker: function() {
  return d4() ? { available: false, error: { code: i3, message: "this api can be only called in parent window" } } : e3() ? h3("shareTargetPicker", true) : { available: false, error: { code: t, message: "Need access_token for api call, Please login first" } };
}, multipleLiffTransition: function() {
  var e11 = g4("multipleLiffTransition");
  return e11 && e11.permission ? u2() ? { available: true } : { available: false, error: { code: i3, message: "multipleLiffTransition is available only in the LINE App browser" } } : { available: false, error: { code: i3, message: "multipleLiffTransition is not allowed in this LIFF app" } };
}, subwindowOpen: S4, scanCodeV2: function() {
  if (!e3()) return { available: false, error: { code: t, message: "Need access_token for api call, Please login first" } };
  var e11 = S4();
  return e11.available ? h3("scanCodeV2", true) : e11;
}, addToHomeScreen: function() {
  return d4() ? { available: false, error: { code: i3, message: "this api can be only called in parent window" } } : h3("addToHomeScreen");
}, skipChannelVerificationScreen: function() {
  var e11 = E3();
  return e11 ? "square_chat" === e11.type ? { available: false, error: { code: i3, message: "skipChannelVerificationScreen is not allowed in OpenChat" } } : h3("skipChannelVerificationScreen") : { available: false, error: { code: i3, message: "Context is not found" } };
}, createShortcutOnHomeScreen: function() {
  if (d4()) return { available: false, error: { code: i3, message: "this api can be only called in parent window" } };
  if (!e3()) return { available: false, error: { code: t, message: "Need access_token for api call, Please login first" } };
  var e11 = e6();
  return "android" !== e11 && "ios" !== e11 ? { available: false, error: { code: i3, message: "this api can be only called in mobile device" } } : h3("addToHomeV2", true, "createShortcutOnHomeScreen");
}, internalCreateShortcutOnHomeScreen: function() {
  if (d4()) return { available: false, error: { code: i3, message: "this api can be only called in parent window" } };
  if (!e3()) return { available: false, error: { code: t, message: "Need access_token for api call, Please login first" } };
  var e11 = e6();
  if ("android" !== e11 && "ios" !== e11) return { available: false, error: { code: i3, message: "this api can be only called in mobile device" } };
  var r10 = h3("addToHomeV2", true, "internalCreateShortcutOnHomeScreen");
  return r10.available ? h3("addToHomeLineScheme", true, "internalCreateShortcutOnHomeScreen") : r10;
}, iap: function() {
  return u2() ? e3() ? d4() ? { available: false, error: { code: i3, message: "this api can be only called in parent window" } } : h3("iap", false, "In-App Purchase") : { available: false, error: { code: t, message: "Need access_token for api call, Please login first" } } : { available: false, error: { code: i3, message: "In-App Purchase is not allowed in external browser" } };
}, requestFriendship: function() {
  if (!e3()) return { available: false, error: { code: t, message: "Need access_token for api call, Please login first" } };
  var e11 = E3();
  return (null == e11 ? void 0 : e11.hasLinkedBot) ? S4() : { available: false, error: { code: i3, message: "requestFriendship requires a linked Official Account (bot) for this LIFF app" } };
}, activityGetCallState: function() {
  return h3("activityGetCallState", false, "liff.activity.getCallState");
}, activityGetRecordingState: function() {
  return h3("activityGetRecordingState", false, "liff.activity.getRecordingState");
} };
var y3 = function(e11) {
  return function() {
    var r10 = e11();
    if (!r10.available) throw b(r10.error.code, r10.error.message);
  };
};
var k4 = { scanCode: y3(C4.scanCode), getAdvertisingId: y3(C4.getAdvertisingId), bluetoothLeFunction: y3(C4.bluetoothLeFunction), shareTargetPicker: y3(C4.shareTargetPicker), multipleLiffTransition: y3(C4.multipleLiffTransition), subwindowOpen: y3(C4.subwindowOpen), scanCodeV2: y3(C4.scanCodeV2), addToHomeScreen: y3(C4.addToHomeScreen), skipChannelVerificationScreen: y3(C4.skipChannelVerificationScreen), createShortcutOnHomeScreen: y3(C4.createShortcutOnHomeScreen), internalCreateShortcutOnHomeScreen: y3(C4.internalCreateShortcutOnHomeScreen), iap: y3(C4.iap), requestFriendship: y3(C4.requestFriendship), activityGetCallState: y3(C4.activityGetCallState), activityGetRecordingState: y3(C4.activityGetRecordingState) };
function T4(e11) {
  if (!(function(e12) {
    return w3.some(function(r11) {
      return r11 === e12;
    });
  })(e11)) throw b(E, "Unexpected API name.");
  var r10 = C4[e11];
  return !r10 || r10().available;
}
var F4 = (function(a9) {
  function n6() {
    var e11 = a9.apply(this, __spreadArray([], __read(arguments), false)) || this;
    return e11.hooks = {}, e11;
  }
  return __extends(n6, a9), Object.defineProperty(n6.prototype, "name", { get: function() {
    return "isApiAvailable";
  }, enumerable: false, configurable: true }), n6.prototype.install = function() {
    return function(e11) {
      return T4(e11);
    };
  }, n6;
})(a);

// node_modules/@liff/check-availability/lib/index.es.js
var e7 = (function() {
  function t2() {
  }
  return t2.prototype.invoke = function(t3) {
    var i7 = k4[t3];
    return !!i7 && (i7(), true);
  }, t2;
})();
var r7 = (function() {
  function t2(t3) {
    this.liff = t3;
  }
  return t2.prototype.invoke = function(t3) {
    return this.liff.checkFeature(t3);
  }, t2;
})();
var o3 = (function() {
  function n6(o6) {
    p2(r4(), n6.SDK_VERSION_SUPPORTING_NEW) >= 0 ? this.impl = new e7() : this.impl = new r7(o6);
  }
  return Object.defineProperty(n6, "SDK_VERSION_SUPPORTING_NEW", { get: function() {
    return "2.11.0";
  }, enumerable: false, configurable: true }), n6.prototype.invoke = function(t2) {
    return this.impl.invoke(t2);
  }, n6;
})();

// node_modules/@liff/extensions/lib/es/index.js
var u3 = function(t2, n6) {
  return u3 = Object.setPrototypeOf || { __proto__: [] } instanceof Array && function(t3, n7) {
    t3.__proto__ = n7;
  } || function(t3, n7) {
    for (var e11 in n7) Object.prototype.hasOwnProperty.call(n7, e11) && (t3[e11] = n7[e11]);
  }, u3(t2, n6);
};
function l6(t2, n6, e11, o6) {
  return new (e11 || (e11 = Promise))(function(r10, i7) {
    function c12(t3) {
      try {
        l15(o6.next(t3));
      } catch (n7) {
        i7(n7);
      }
    }
    function u13(t3) {
      try {
        l15(o6.throw(t3));
      } catch (n7) {
        i7(n7);
      }
    }
    function l15(t3) {
      var n7;
      t3.done ? r10(t3.value) : (n7 = t3.value, n7 instanceof e11 ? n7 : new e11(function(t4) {
        t4(n7);
      })).then(c12, u13);
    }
    l15((o6 = o6.apply(t2, n6 || [])).next());
  });
}
function s5(t2, n6) {
  var e11, o6, r10, i7, c12 = { label: 0, sent: function() {
    if (1 & r10[0]) throw r10[1];
    return r10[1];
  }, trys: [], ops: [] };
  return i7 = { next: u13(0), throw: u13(1), return: u13(2) }, "function" == typeof Symbol && (i7[Symbol.iterator] = function() {
    return this;
  }), i7;
  function u13(i8) {
    return function(u14) {
      return (function(i9) {
        if (e11) throw new TypeError("Generator is already executing.");
        for (; c12; ) try {
          if (e11 = 1, o6 && (r10 = 2 & i9[0] ? o6.return : i9[0] ? o6.throw || ((r10 = o6.return) && r10.call(o6), 0) : o6.next) && !(r10 = r10.call(o6, i9[1])).done) return r10;
          switch (o6 = 0, r10 && (i9 = [2 & i9[0], r10.value]), i9[0]) {
            case 0:
            case 1:
              r10 = i9;
              break;
            case 4:
              return c12.label++, { value: i9[1], done: false };
            case 5:
              c12.label++, o6 = i9[1], i9 = [0];
              continue;
            case 7:
              i9 = c12.ops.pop(), c12.trys.pop();
              continue;
            default:
              if (!(r10 = c12.trys, (r10 = r10.length > 0 && r10[r10.length - 1]) || 6 !== i9[0] && 2 !== i9[0])) {
                c12 = 0;
                continue;
              }
              if (3 === i9[0] && (!r10 || i9[1] > r10[0] && i9[1] < r10[3])) {
                c12.label = i9[1];
                break;
              }
              if (6 === i9[0] && c12.label < r10[1]) {
                c12.label = r10[1], r10 = i9;
                break;
              }
              if (r10 && c12.label < r10[2]) {
                c12.label = r10[2], c12.ops.push(i9);
                break;
              }
              r10[2] && c12.ops.pop(), c12.trys.pop();
              continue;
          }
          i9 = n6.call(t2, c12);
        } catch (u15) {
          i9 = [6, u15], o6 = 0;
        } finally {
          e11 = r10 = 0;
        }
        if (5 & i9[0]) throw i9[1];
        return { value: i9[0] ? i9[1] : void 0, done: true };
      })([i8, u14]);
    };
  }
}
var a5 = false;
var f2 = function() {
  return a5;
};
var p5 = (function(t2) {
  function n6() {
    return null !== t2 && t2.apply(this, arguments) || this;
  }
  return (function(t3, n7) {
    if ("function" != typeof n7 && null !== n7) throw new TypeError("Class extends value " + String(n7) + " is not a constructor or null");
    function e11() {
      this.constructor = t3;
    }
    u3(t3, n7), t3.prototype = null === n7 ? Object.create(n7) : (e11.prototype = n7.prototype, new e11());
  })(n6, t2), Object.defineProperty(n6.prototype, "name", { get: function() {
    return "_legacyExtensionsEnabled";
  }, enumerable: false, configurable: true }), n6.prototype.install = function() {
    a5 = true;
  }, n6;
})(a);
function y4() {
  var t2;
  return "ios" === e6() ? (t2 = r5()) && p2(t2, "9.19.0") < 0 ? "https://static.line-scdn.net/liff/edge/2/ios-918-extensions_2_22_0.js" : "https://static.line-scdn.net/liff/edge/2/ios-extensions_2_22_0.js" : "https://static.line-scdn.net/liff/edge/2/non-ios-extensions_2_22_0.js";
}
function d5() {
  var o6 = new Promise(function(e11, o7) {
    var r10 = document.createElement("script");
    r10.onload = function() {
      var r11 = window.liffClientExtension;
      r11 ? e11(r11) : o7(b(I, "Unable to load client features. (Extension is empty)"));
    }, r10.onerror = function(e12) {
      o7(b(I, "Unable to load client features.", { cause: e12 }));
    }, r10.src = y4(), r10.type = "text/javascript", document.body.appendChild(r10);
  });
  return D2(o6, 1e4);
}
function h4() {
  return f2() ? (function() {
    return l6(this, void 0, void 0, function() {
      return s5(this, function(t2) {
        switch (t2.label) {
          case 0:
            return [3, 2];
          case 1:
            return [2, t2.sent().default];
          case 2:
            return [2, d5()];
        }
      });
    });
  })() : Promise.resolve(void 0);
}

// node_modules/@liff/logout/lib/index.es.js
function o4() {
  tn();
}
var e8 = (function(r10) {
  function n6() {
    return null !== r10 && r10.apply(this, arguments) || this;
  }
  return __extends(n6, r10), Object.defineProperty(n6.prototype, "name", { get: function() {
    return "logout";
  }, enumerable: false, configurable: true }), n6.prototype.install = function() {
    return function() {
      return o4();
    };
  }, n6;
})(a);

// node_modules/@liff/permanent-link/lib/index.es.js
var g5 = /([\x90\x9D\x81\x8D\x8F<"{|}>\\^`“›„•‚ŽŠ…’—ž–‘”‡™‰ŒšŸ‹œ†¥¿©áÄýÍÎðô]|\n|.*#.*#|%(?![0-9A-Fa-f]{2})[^%]{0,2})/;
var v3 = function(n6) {
  if (g5.test(n6)) throw b(E, "invalid URL.");
  var t2 = new URL(n6), r10 = t2.username, e11 = t2.password, i7 = t2.hash, a9 = t2.search;
  return { username: r10, password: e11, pathname: t2.pathname, hash: i7, origin: t2.origin, search: a9 };
};
var w4 = function(n6) {
  return n6.substring(1).split("&").filter(function(n7) {
    return !/^liff\./.test(n7) && Boolean(n7);
  });
};
var x3 = function(n6) {
  return encodeURIComponent(n6).replace(/[!'()*]/g, function(n7) {
    return "%" + n7.charCodeAt(0).toString(16).toUpperCase();
  });
};
var U4 = function(e11, i7) {
  var a9 = (function(r10, e12) {
    for (var i8 = __spreadArray([], __read(r10), false), a10 = 0; a10 < e12.length; a10++) {
      var o6 = e12[a10], c12 = i8.indexOf(o6);
      c12 > -1 && i8.splice(c12, 1);
    }
    return i8;
  })((function(n6) {
    var e12, i8, a10 = n6.replace(/\+/g, "%2B"), o6 = new URLSearchParams(a10), c12 = [];
    try {
      for (var s12 = __values(o6.entries()), u13 = s12.next(); !u13.done; u13 = s12.next()) {
        var f13 = __read(u13.value, 2), l15 = f13[0], h12 = f13[1];
        c12.push("".concat(x3(l15), "=").concat(x3(h12)));
      }
    } catch (m13) {
      e12 = { error: m13 };
    } finally {
      try {
        u13 && !u13.done && (i8 = s12.return) && i8.call(s12);
      } finally {
        if (e12) throw e12.error;
      }
    }
    if (0 === c12.length) return [""];
    var p13 = n6.split("&");
    return c12.map(function(n7, t2) {
      return n7.endsWith("=") && !p13[t2].endsWith("=") ? n7.slice(0, -1) : n7;
    });
  })(w4(e11).join("&")), w4(i7)).join("&");
  return "" !== a9 ? "?".concat(a9) : "";
};
var y5 = function(n6, t2) {
  return 0 === t2.indexOf(n6) && (n6.endsWith("/") && (n6 = n6.substring(0, n6.length - 1)), void 0 === t2[n6.length] || "/" === t2[n6.length]);
};
var b3 = function(n6, t2) {
  var r10 = v3(n6), e11 = new URL(t2);
  if (r10.username !== e11.username || r10.password !== e11.password) throw b(E, "invalid URL.");
  if (e11.origin !== r10.origin || !y5(e11.pathname, r10.pathname)) throw b(E, "invalid URL.");
};
var C5 = (function(r10) {
  function o6() {
    var e11 = r10.apply(this, __spreadArray([], __read(arguments), false)) || this;
    return e11.extraParams = "", e11.getAndValidateContext = function() {
      var n6 = E3();
      if (!n6) throw b(I, "Could not get Context from server.");
      if (!n6.endpointUrl) throw b(I, "Could not get endpointUrl from server.");
      if (!n6.permanentLinkPattern) throw b(I, "Could not get permanentLinkPattern from server.");
      return n6;
    }, e11.createUrl = function() {
      var n6 = e11.getAndValidateContext(), t2 = window.location, r11 = t2.pathname, i7 = t2.search, a9 = t2.hash, o7 = t2.origin, s12 = new URL(n6.endpointUrl);
      if (s12.origin !== o7 || !y5(s12.pathname, r11)) throw b(T, "Current page is not under entrypoint.");
      var l15 = r11.substring(s12.pathname.length);
      l15.length > 0 && "/" !== l15[0] && (l15 = "/" + l15);
      var p13 = new RegExp("^".concat(A.join("|"))), d12 = a9.substring(1).split("&").filter(function(n7) {
        return !p13.test(n7) && Boolean(n7);
      }).join("&"), g11 = d12 === s12.hash.substring(1) ? "" : d12, v11 = function(n7) {
        return n7.substring(1).split("&").filter(function(n8) {
          return !/liff\.state/.test(n8) && Boolean(n8);
        });
      }, w10 = v11(i7), x6 = v11(s12.search);
      e11.extraParams && w10.push(e11.extraParams);
      for (var U7 = 0; U7 < x6.length; U7++) {
        var b8 = x6[U7], C8 = w10.indexOf(b8);
        C8 > -1 && w10.splice(C8, 1);
      }
      var L7 = w10.join("&"), P4 = "".concat(l15).concat("" !== L7 ? "?".concat(L7) : "").concat(g11 ? "#".concat(g11) : "");
      return "".concat(a2).concat(c4().liffId).concat(P4);
    }, e11.createUrlBy = function(n6) {
      return __awaiter(e11, void 0, void 0, function() {
        var t2, r11, e12, i7, o7, u13;
        return __generator(this, function(a9) {
          if (!(t2 = c4().liffId)) throw b(I, "Should run after liff init.");
          return r11 = this.getAndValidateContext(), b3(n6, r11.endpointUrl), e12 = v3(n6), i7 = new URL(r11.endpointUrl), o7 = r11.miniDomainAllowed ? c2 : a2, u13 = r11.miniDomainAllowed && r11.miniAppId ? r11.miniAppId : t2, [2, o7.concat(u13, (w10 = e12.pathname, x6 = i7.pathname, y10 = w10.substring(x6.length), "/" === y10 ? "" : (y10.length > 0 && "/" !== y10[0] && (y10 = "/" + y10), y10)), U4(e12.search, i7.search), (p13 = e12.hash, d12 = new RegExp("^".concat(A.join("|"))), g11 = p13.substring(1).split("&").filter(function(n7) {
            return !d12.test(n7) && Boolean(n7);
          }).join("&"), g11 ? "#".concat(g11) : ""))];
          var p13, d12, g11, w10, x6, y10;
        });
      });
    }, e11.setExtraQueryParam = function(n6) {
      e11.extraParams = n6;
    }, e11.install = function() {
      return { createUrl: e11.createUrl, createUrlBy: e11.createUrlBy, setExtraQueryParam: e11.setExtraQueryParam };
    }, e11;
  }
  return __extends(o6, r10), Object.defineProperty(o6.prototype, "name", { get: function() {
    return "permanentLink";
  }, enumerable: false, configurable: true }), o6;
})(a);
var L4 = new C5();

// node_modules/@liff/server-api/lib/index.es.js
function c5(a9) {
  return __awaiter(this, void 0, void 0, function() {
    var e11, r10, s12;
    return __generator(this, function(t2) {
      switch (t2.label) {
        case 0:
          if (!a9.ok) return [3, 4];
          t2.label = 1;
        case 1:
          return t2.trys.push([1, 3, , 4]), [4, a9.json()];
        case 2:
          return [2, t2.sent()];
        case 3:
          return t2.sent(), [2, a9];
        case 4:
          return e11 = String(a9.status), r10 = w.has(e11) ? e11 : e2, [4, a9.json().catch(function() {
            throw b(r10, a9.statusText);
          })];
        case 5:
          throw s12 = t2.sent(), b(s12.error || s12.errorCode || r10, s12.error_description || s12.message);
      }
    });
  });
}
function u4(e11) {
  var t2 = (function(e12) {
    if (e12) return e12;
    var t3 = x2();
    if (!t3) throw b(t, "Need access_token for api call, Please login first");
    return { "Content-Type": "application/json", Accept: "application/json", Authorization: "Bearer ".concat(t3) };
  })(e11 && e11.headers);
  return __assign(__assign({}, e11), { headers: t2 });
}
function f3(e11, t2) {
  var a9;
  try {
    a9 = u4(t2);
  } catch (n6) {
    return Promise.reject(n6);
  }
  return fetch(e11, a9).then(c5);
}
function p6(e11, t2) {
  var a9;
  try {
    a9 = u4(t2);
  } catch (n6) {
    return Promise.reject(n6);
  }
  return fetch(e11, a9);
}
function h5(e11) {
  var t2 = e11.subdomain, a9 = void 0 === t2 ? "api" : t2, n6 = e11.pathname;
  return "https://".concat(a9, ".").concat("line.me", "/").concat(n6);
}
var m5 = { token: h5({ pathname: "oauth2/v2.1/token" }), certs: h5({ pathname: "oauth2/v2.1/certs" }), "openid-configuration": h5({ subdomain: "access", pathname: ".well-known/openid-configuration" }), authorize: h5({ subdomain: "access", pathname: "liff/v1/authorize" }), profile: h5({ pathname: "v2/profile" }), message: h5({ pathname: "message/v3/share" }), friendship: h5({ pathname: "friendship/v1/status" }), shareTargetPicker: h5({ subdomain: "access", pathname: "oauth2/v2.1/liff/shareTargetPicker" }), shareTargetPickerOtt: h5({ pathname: "liff/v2/apps" }), shareTargetPickerResult: h5({ subdomain: "access", pathname: "oauth2/v2.1/liff/shareTargetPicker/result" }), apps: h5({ pathname: "liff/v2/apps" }), subWindowGetMSIT: h5({ pathname: "liff/v2/sub/msit" }), subWindowGetMSTByMSIT: h5({ pathname: "liff/v2/sub/mst" }), subWindowSubscribe: h5({ subdomain: "liff", pathname: "liff/v2/sub/waitResult" }), subWindowPost: h5({ pathname: "liff/v2/sub/result" }), subWindowGetAppData: h5({ pathname: "liff/v2/sub/appData" }), subWindowGetOrigin: function(e11) {
  return h5({ pathname: "liff/v2/sub/".concat(e11, "/origin") });
}, accessTokenVerify: h5({ pathname: "oauth2/v2.1/verify" }), unauthorizedPermissions: h5({ subdomain: "liff", pathname: "liff/v2/incrementalAgreement/unauthorizedPermissions" }), permanentLink: h5({ subdomain: "liff", pathname: "liff/v2/permanentLink" }), createShortcutOnHomeScreen: h5({ subdomain: "liff-shortcut", pathname: "api/shortcut" }), iapVirtualConfirm: h5({ pathname: "iap/v1/product/virtualConfirm" }), oaAddFriendRateLimit: h5({ subdomain: "liff", pathname: "liff/v2/oaadd/rateLimit" }) };
function l7(e11) {
  return m5[e11];
}
function d6(e11) {
  return f3("".concat(l7("accessTokenVerify"), "?access_token=").concat(encodeURIComponent(e11)), { headers: { "Content-Type": "application/json", Accept: "application/json" } });
}

// node_modules/@liff/message-bus/lib/index.es.js
var d7 = "liff.subwindow.identifier";
var u5 = "liff.subwindow.cryptokey";
var l8 = __assign(__assign({}, L), { GET_DATA: "getData", SET_DATA: "setData", NOT_FOUND: "notFound", TEARDOWN: "teardown" });
var f4 = { BROADCAST: "broadcast", COMMAND: "command" };
var h6 = { MAIN: "main", SUB: "sub" };
var m6 = "AES-GCM";
var y6 = function(e11) {
  return __awaiter(void 0, void 0, void 0, function() {
    var t2;
    return __generator(this, function(n6) {
      switch (n6.label) {
        case 0:
          return n6.trys.push([0, 2, , 3]), [4, window.crypto.subtle.importKey("jwk", { kty: "oct", k: e11, alg: "A128GCM", ext: true }, { name: m6 }, false, ["encrypt", "decrypt"])];
        case 1:
          return [2, n6.sent()];
        case 2:
          throw t2 = n6.sent(), b(e2, t2);
        case 3:
          return [2];
      }
    });
  });
};
var w5 = function(e11, i7, r10) {
  return __awaiter(void 0, void 0, void 0, function() {
    var t2, a9, o6, d12;
    return __generator(this, function(n6) {
      switch (n6.label) {
        case 0:
          return n6.trys.push([0, 3, , 4]), t2 = new TextEncoder().encode(e11), [4, y6(i7)];
        case 1:
          return a9 = n6.sent(), [4, window.crypto.subtle.encrypt({ name: m6, iv: t2 }, a9, new TextEncoder().encode(r10))];
        case 2:
          return o6 = n6.sent(), [2, btoa(new Uint8Array(o6).reduce(function(e12, t3) {
            return e12 + String.fromCharCode(t3);
          }, ""))];
        case 3:
          throw d12 = n6.sent(), b(e2, d12);
        case 4:
          return [2];
      }
    });
  });
};
var g6 = function(e11, i7, r10) {
  return __awaiter(void 0, void 0, void 0, function() {
    var t2, a9, o6, d12, u13, l15, f13;
    return __generator(this, function(n6) {
      switch (n6.label) {
        case 0:
          return n6.trys.push([0, 3, , 4]), t2 = new TextEncoder().encode(e11), [4, y6(i7)];
        case 1:
          for (a9 = n6.sent(), o6 = atob(r10), d12 = new Uint8Array(o6.length), u13 = 0; u13 < o6.length; u13++) d12[u13] = o6.charCodeAt(u13);
          return [4, window.crypto.subtle.decrypt({ name: m6, iv: t2 }, a9, d12.buffer)];
        case 2:
          return l15 = n6.sent(), [2, new TextDecoder().decode(new Uint8Array(l15))];
        case 3:
          throw f13 = n6.sent(), b(e2, f13);
        case 4:
          return [2];
      }
    });
  });
};
var b4 = function(e11, t2) {
  return E4(e11) === E4(t2);
};
var E4 = function(e11) {
  return "".concat(e11.identifier, "-").concat(e11.action, "-").concat(e11.timestamp);
};
var A4 = function(e11) {
  return Object.keys(L).map(function(e12) {
    return L[e12];
  }).includes(e11) ? f4.BROADCAST : f4.COMMAND;
};
function T5() {
  var e11 = document.createElement("form");
  e11.method = "POST", e11.action = "$MESSAGE_HANDLER_URL";
  var t2 = document.createElement("input");
  t2.type = "hidden", t2.name = "identifier", t2.value = "$IDENTIFIER", e11.appendChild(t2), document.body.appendChild(e11), e11.submit();
}
var D4 = function(o6) {
  void 0 === o6 && (o6 = h6.MAIN);
  var v11 = this;
  this.identification = { identifier: "", cryptoKey: "" }, this.messageHandlerInstance = null, this.listeners = /* @__PURE__ */ new Map(), this.sentMessages = [], this.generateIdentification = function() {
    return __awaiter(v11, void 0, void 0, function() {
      var e11, i7, r10, o7, l15;
      return __generator(this, function(f13) {
        switch (f13.label) {
          case 0:
            return e11 = new URLSearchParams(window.location.search), i7 = function(t2) {
              var n6 = e11.get("liff.state");
              return n6 ? new URLSearchParams(n6).get(t2) : null;
            }, r10 = this, l15 = { identifier: this.windowType === h6.MAIN ? E2(12) : e11.get(d7) || i7(d7) || "" }, this.windowType !== h6.MAIN ? [3, 2] : [4, __awaiter(void 0, void 0, void 0, function() {
              var e12, t2, i8;
              return __generator(this, function(n6) {
                switch (n6.label) {
                  case 0:
                    return n6.trys.push([0, 3, , 4]), [4, window.crypto.subtle.generateKey({ name: m6, length: 128 }, true, ["encrypt", "decrypt"])];
                  case 1:
                    return e12 = n6.sent(), [4, window.crypto.subtle.exportKey("jwk", e12)];
                  case 2:
                    if (!(t2 = n6.sent()) || !t2.k) throw b(e2, "failed to generate key");
                    return [2, t2.k];
                  case 3:
                    throw i8 = n6.sent(), b(e2, i8);
                  case 4:
                    return [2];
                }
              });
            })];
          case 1:
            return o7 = f13.sent(), [3, 3];
          case 2:
            o7 = e11.get(u5) || i7(u5) || "", f13.label = 3;
          case 3:
            return r10.identification = (l15.cryptoKey = o7, l15), [2];
        }
      });
    });
  }, this.hasIdentification = function() {
    var e11 = v11.identification, t2 = e11.identifier, n6 = e11.cryptoKey;
    return "string" == typeof t2 && "string" == typeof n6 && t2.length > 0 && n6.length > 0;
  }, this.isReady = function() {
    return v11.hasIdentification() && !!v11.messageHandlerInstance;
  }, this.setup = function() {
    return __awaiter(v11, void 0, void 0, function() {
      var e11, t2, i7, r10, a9, o7 = this;
      return __generator(this, function(n6) {
        switch (n6.label) {
          case 0:
            return this.messageHandlerInstance ? [2] : [4, this.generateIdentification()];
          case 1:
            if (n6.sent(), !(e11 = this.identification.identifier)) return [2];
            if (t2 = /^[a-zA-Z0-9]+$/gm, !e11.match(t2)) throw b(e2, "Invalid identifier");
            return (i7 = document.createElement("iframe")).style.display = "none", i7.src = "about:blank", document.body.appendChild(i7), null === (a9 = null == i7 ? void 0 : i7.contentWindow) || void 0 === a9 || a9.window.eval("(".concat(T5.toString().replace("$MESSAGE_HANDLER_URL", "".concat("https://liff-subwindow.line.me/liff/v2/sub/messageHandler")).replace("$IDENTIFIER", e11.split("'")[0]), ")()")), r10 = "iframe-".concat(e11, "-ready"), [4, new Promise(function(e12) {
              var t3 = function(n7) {
                n7.data[r10] && (o7.messageHandlerInstance = i7, window.addEventListener("message", o7.proxyToListeners), e12(), document.removeEventListener("message", t3));
              };
              window.addEventListener("message", t3);
            })];
          case 2:
            return [2, n6.sent()];
        }
      });
    });
  }, this.teardown = function() {
    return __awaiter(v11, void 0, void 0, function() {
      var e11, t2;
      return __generator(this, function(n6) {
        switch (n6.label) {
          case 0:
            return this.isReady() ? [4, this.send({ eventName: l8.TEARDOWN })] : [3, 2];
          case 1:
            n6.sent(), window.removeEventListener("message", this.proxyToListeners), this.listeners.clear(), null === (t2 = null === (e11 = this.messageHandlerInstance) || void 0 === e11 ? void 0 : e11.parentNode) || void 0 === t2 || t2.removeChild(this.messageHandlerInstance), this.messageHandlerInstance = null, n6.label = 2;
          case 2:
            return [2];
        }
      });
    });
  }, this.listen = function(e11) {
    v11.listeners.set(e11, e11);
  }, this.listenRepliedEvent = function(e11, t2) {
    var n6 = function(i7) {
      i7.replyTarget && b4(i7.replyTarget, e11) && (t2(i7), v11.listeners.delete(n6));
    };
    v11.listeners.set(n6, n6);
  }, this.send = function(e11) {
    return __awaiter(v11, void 0, void 0, function() {
      var t2, i7, r10, a9, o7 = this;
      return __generator(this, function(n6) {
        switch (n6.label) {
          case 0:
            if (!this.isReady()) throw b("message bus is not ready to send message");
            return i7 = { action: A4(e11.eventName), identifier: this.identification.identifier || "", timestamp: (/* @__PURE__ */ new Date()).getTime() }, [4, this.getEncryptedContext(e11)];
          case 1:
            return i7.context = n6.sent(), t2 = i7, null === (a9 = null === (r10 = this.messageHandlerInstance) || void 0 === r10 ? void 0 : r10.contentWindow) || void 0 === a9 || a9.postMessage({ messageBusEvent: t2 }, "*"), this.sentMessages.push(E4(t2)), [4, new Promise(function(e12) {
              o7.listenRepliedEvent(t2, function(t3) {
                e12(t3.context);
              });
            })];
          case 2:
            return [2, n6.sent()];
        }
      });
    });
  }, this.reply = function(e11, i7) {
    return __awaiter(v11, void 0, void 0, function() {
      var t2, r10, a9, o7;
      return __generator(this, function(n6) {
        switch (n6.label) {
          case 0:
            if (!this.isReady()) throw b("message bus is not ready to send message");
            if (!e11.identifier || !e11.timestamp) throw b(e2, "target message is not valid");
            return r10 = { action: f4.BROADCAST }, [4, this.getEncryptedContext(i7)];
          case 1:
            return r10.context = n6.sent(), r10.identifier = this.identification.identifier || "", r10.timestamp = (/* @__PURE__ */ new Date()).getTime(), r10.replyTarget = { action: e11.action, identifier: e11.identifier, timestamp: e11.timestamp }, t2 = r10, null === (o7 = null === (a9 = this.messageHandlerInstance) || void 0 === a9 ? void 0 : a9.contentWindow) || void 0 === o7 || o7.postMessage({ messageBusEvent: t2 }, "*"), this.sentMessages.push(E4(t2)), [2];
        }
      });
    });
  }, this.setData = function(e11, t2) {
    void 0 === e11 && (e11 = "appData"), v11.send({ eventName: l8.SET_DATA, key: e11, data: t2 });
  }, this.getData = function() {
    for (var e11 = [], s12 = 0; s12 < arguments.length; s12++) e11[s12] = arguments[s12];
    return __awaiter(v11, __spreadArray([], __read(e11), false), void 0, function(e12) {
      return void 0 === e12 && (e12 = "appData"), __generator(this, function(t2) {
        switch (t2.label) {
          case 0:
            return [4, this.send({ eventName: l8.GET_DATA, key: e12 })];
          case 1:
            return [2, t2.sent()];
        }
      });
    });
  }, this.proxyToListeners = function(i7) {
    return __awaiter(v11, void 0, void 0, function() {
      var r10, s12 = this;
      return __generator(this, function(a9) {
        return r10 = i7.data.messageBusEvent, "https://liff-subwindow.line.me" !== i7.origin ? [2] : r10 ? (this.sentMessages.includes(E4(r10)) || r10.identifier !== this.identification.identifier || r10.action !== f4.BROADCAST && !r10.replyTarget || this.listeners.forEach(function(i8) {
          return __awaiter(s12, void 0, void 0, function() {
            var t2, s13, a10;
            return __generator(this, function(n6) {
              switch (n6.label) {
                case 0:
                  return t2 = i8, s13 = [__assign({}, r10)], a10 = {}, [4, this.getDecryptedContext(r10.context)];
                case 1:
                  return t2.apply(void 0, [__assign.apply(void 0, s13.concat([(a10.context = n6.sent(), a10)]))]), [2];
              }
            });
          });
        }), [2]) : [2];
      });
    });
  }, this.getEncryptedContext = function(e11) {
    return __awaiter(v11, void 0, void 0, function() {
      var t2, i7, r10, s12, a9, o7, c12;
      return __generator(this, function(n6) {
        switch (n6.label) {
          case 0:
            return t2 = this.identification, i7 = t2.identifier, r10 = t2.cryptoKey, a9 = (s12 = JSON).stringify, c12 = { eventName: e11.eventName, key: e11.key ? e11.key : void 0 }, e11.data ? [4, w5(i7, r10, JSON.stringify(e11.data))] : [3, 2];
          case 1:
            return o7 = n6.sent(), [3, 3];
          case 2:
            o7 = void 0, n6.label = 3;
          case 3:
            return [2, a9.apply(s12, [(c12.data = o7, c12)])];
        }
      });
    });
  }, this.getDecryptedContext = function(i7) {
    return __awaiter(v11, void 0, void 0, function() {
      var t2, r10, s12, a9, o7, c12, d12, u13;
      return __generator(this, function(n6) {
        switch (n6.label) {
          case 0:
            return t2 = this.identification, r10 = t2.identifier, s12 = t2.cryptoKey, (a9 = JSON.parse(i7)).data && "string" == typeof a9.data ? (u13 = (d12 = JSON).parse, [4, g6(r10, s12, a9.data)]) : [3, 2];
          case 1:
            return c12 = u13.apply(d12, [n6.sent()]), [3, 3];
          case 2:
            c12 = void 0, n6.label = 3;
          case 3:
            return o7 = c12, [2, __assign(__assign({}, a9), { data: o7 })];
        }
      });
    });
  }, this.windowType = o6;
};

// node_modules/@liff/native-bridge/lib/index.es.js
function l9(e11) {
  return new CustomEvent(D, { detail: e11 });
}
!(function() {
  if ("undefined" != typeof window && "function" != typeof window.CustomEvent) {
    let t2 = function(t3, e11) {
      var i7 = e11 || {}, o6 = i7.bubbles, n6 = void 0 !== o6 && o6, a9 = i7.cancelable, r10 = void 0 !== a9 && a9, d12 = i7.detail, l15 = void 0 === d12 ? void 0 : d12, f13 = document.createEvent("CustomEvent");
      return f13.initCustomEvent(t3, n6, r10, l15), f13;
    };
    t2.prototype = Event.prototype, window.CustomEvent = t2;
  }
})();
var f5 = {};
var c6 = false;
function s6(e11, i7) {
  c6 || (c6 = true, window.addEventListener(D, function(t2) {
    t2 && t2.detail && t2.detail.type && f5[t2.detail.type] && f5[t2.detail.type].forEach(function(e12) {
      return e12(t2);
    });
  })), f5[e11] ? f5[e11].push(i7) : f5[e11] = [i7];
}
function u6(t2, e11) {
  var i7 = f5[t2];
  if (i7 && Array.isArray(i7)) {
    var o6 = i7.indexOf(e11);
    o6 >= 0 && i7.splice(o6, 1);
  }
}
function v4(t2) {
  var i7 = {};
  try {
    i7 = JSON.parse(t2);
  } catch (r10) {
    throw b(E, r10.message);
  }
  var a9 = l9(i7);
  i.debug("[client dispatchEvent to js]", { type: a9.type, detail: a9.detail }), window.dispatchEvent(a9);
}
function p7(t2, a9, d12) {
  void 0 === a9 && (a9 = {}), void 0 === d12 && (d12 = "");
  var l15 = w2();
  if (!l15) throw b(i3, "Invalid featureToken for client features");
  if (!window._liff || !window._liff.postMessage) throw b(E, "postMessage is not available from client");
  i.debug("[js postMessage to client]", t2, d12, a9), window._liff.postMessage(t2, l15, d12, JSON.stringify(a9));
}
function w6(t2, e11, l15) {
  return void 0 === e11 && (e11 = {}), void 0 === l15 && (l15 = { once: true }), w2() ? (l15 = __assign({ callbackId: E2(12), once: true }, l15), new Promise(function(i7, n6) {
    var a9 = function(e12) {
      if (e12 && e12.detail) {
        var r10 = e12.detail.callbackId === l15.callbackId, d12 = "string" != typeof e12.detail.callbackId;
        (r10 || d12) && (l15.once && u6(t2, a9), i.debug("[callback detail]", e12.detail), e12.detail.error ? n6(e12.detail.error) : e12.detail.data ? i7(e12.detail.data) : n6(e12.detail));
      }
      n6();
    };
    s6(t2, a9), p7(t2, e11, l15.callbackId);
  })) : Promise.reject(b(i3, "Invalid featureToken for client features"));
}

// node_modules/@liff/close-window/lib/index.es.js
function r8() {
  var o6 = r5();
  null !== o6 && ("ios" === e6() && p2(o6, "9.19") >= 0 || "android" === e6() && p2(o6, "11.6.0") >= 0) ? location.href = "liff://close" : window._liff && window._liff.postMessage ? null !== o6 && p2(o6, "10.15.0") >= 0 ? "ios" === e6() ? window._liff.postMessage("closeWindow", "") : window._liff.postMessage("closeWindow", "", "", "") : w6("closeWindow") : window.close();
}
var l10 = (function(i7) {
  function n6() {
    return null !== i7 && i7.apply(this, arguments) || this;
  }
  return __extends(n6, i7), Object.defineProperty(n6.prototype, "name", { get: function() {
    return "closeWindow";
  }, enumerable: false, configurable: true }), n6.prototype.install = function() {
    return function() {
      return r8();
    };
  }, n6;
})(a);

// node_modules/@liff/sub-window/lib/index.es.js
function G2(e11) {
  var t2 = l7("subWindowGetOrigin");
  return f3(t2(e11));
}
var V3 = {};
function F5(e11, t2) {
  e11 && V3[e11] && V3[e11].forEach(function(e12) {
    e12(t2);
  });
}
function _4(e11, t2) {
  V3[e11] || (V3[e11] = []), V3[e11].push(t2);
}
function q3(e11, t2) {
  if (V3[e11]) {
    var n6 = V3[e11].indexOf(t2);
    n6 >= 0 && V3[e11].splice(n6, 1);
  }
}
var z3;
var H2;
var Q2;
var X2;
var Y2;
var Z2 = (function() {
  function e11(e12) {
    this.storage = e12;
  }
  return e11.prototype.getItem = function(e12) {
    return this.storage.getItem("".concat(this.getKeyPrefix(), ":").concat(e12));
  }, e11.prototype.setItem = function(e12, t2) {
    this.storage.setItem("".concat(this.getKeyPrefix(), ":").concat(e12), t2);
  }, e11.prototype.removeItem = function(e12) {
    this.storage.removeItem("".concat(this.getKeyPrefix(), ":").concat(e12));
  }, e11.prototype.clear = function() {
    this.storage.clear();
  }, e11.prototype.getKeyPrefix = function() {
    return "".concat(s2, ":").concat(this.getLiffId());
  }, e11.prototype.getLiffId = function() {
    var e12 = c4().liffId;
    if (!e12) throw b(T, "liffId is necessary for liff.init()");
    return e12;
  }, e11;
})();
var $3 = new Z2(new I2());
var ee = "subWindowStatusUpdated";
function te() {
  var e11 = $3.getItem(ee);
  return null !== e11 && JSON.parse(e11);
}
function ne(e11) {
  $3.setItem(ee, String(e11));
}
function re(e11) {
  z3 = e11;
}
function ie() {
  return z3;
}
function oe() {
  return Q2;
}
function se() {
  return X2;
}
function ue() {
  return __awaiter(this, arguments, void 0, function(e11) {
    return void 0 === e11 && (e11 = h6.MAIN), __generator(this, function(t2) {
      switch (t2.label) {
        case 0:
          return [4, (Y2 = new D4(e11)).setup()];
        case 1:
          return t2.sent(), [2, Y2];
      }
    });
  });
}
function ae() {
  return Y2;
}
var ce = new I2();
var fe = new Z2(z() ? ce : window.sessionStorage);
var le = "mainWindowOrigin";
function de(e11) {
  fe.setItem(le, e11);
}
function me() {
  return fe.getItem(le);
}
function ve(n6) {
  return __awaiter(this, arguments, void 0, function(e11, n7) {
    var r10, i7, o6, s12, u13, a9, c12, f13;
    return void 0 === n7 && (n7 = {}), __generator(this, function(t2) {
      switch (t2.label) {
        case 0:
          if (null == (r10 = ae()) ? void 0 : r10.isReady()) return [3, 5];
          if (i7 = JSON.stringify(n7), o6 = c4().liffId, s12 = me(), !window.opener || !s12 || !o6) throw b(o);
          u13 = false, t2.label = 1;
        case 1:
          return t2.trys.push([1, 3, , 4]), [4, G2(o6)];
        case 2:
          return a9 = t2.sent(), u13 = a9.subwindowCommonModule, [3, 4];
        case 3:
          throw c12 = t2.sent(), i.debug(c12), b(o);
        case 4:
          return f13 = u13 ? s12 : location.origin, [2, new Promise(function(t3) {
            window.addEventListener("message", function n8(r11) {
              (function(e12) {
                if (e12.data && "string" == typeof e12.data.type && [L.SUBMIT, L.CANCEL].includes(e12.data.type)) return true;
                return false;
              })(r11) && (window.removeEventListener("message", n8), t3({ status: e11, result: i7 }));
            }), window.opener.postMessage({ status: e11, result: i7 }, f13);
          })];
        case 5:
          return r10.send({ eventName: e11, data: n7 }), [4, new Promise(function(e12) {
            setTimeout(e12, 500);
          })];
        case 6:
          return t2.sent(), [2, { status: e11, result: JSON.stringify(n7) }];
      }
    });
  });
}
function pe(e11) {
  var t2, n6 = se();
  if (e11.origin === n6) {
    var r10 = e11.data;
    if (r10) {
      var i7, o6 = r10.status, s12 = r10.result;
      try {
        i7 = JSON.parse(s12 || "{}");
      } catch (u13) {
        i7 = {};
      }
      switch (o6) {
        case d:
          window.clearInterval(oe()), be();
          break;
        case L.CANCEL:
        case L.SUBMIT:
          ne(true), window.clearInterval(oe()), window.removeEventListener("message", pe), F5(o6, i7), null === (t2 = ie()) || void 0 === t2 || t2.postMessage({ type: o6 }, se());
          break;
        default:
          i.debug("unexpected message");
      }
    }
  }
}
var he = function(n6) {
  return __awaiter(void 0, void 0, void 0, function() {
    var e11, r10, i7, o6;
    return __generator(this, function(t2) {
      if (te()) return [2];
      switch (e11 = n6.context, r10 = e11.eventName, i7 = e11.data, o6 = ae(), r10) {
        case L.INIT:
          ge(!i7.hasOpener);
          break;
        case L.CANCEL:
        case L.SUBMIT:
          ne(true), F5(r10, i7), null == o6 || o6.reply(n6, { eventName: r10 });
          break;
        case L.CLOSE:
          false === te() && (ne(true), F5(L.CLOSE, {})), be();
      }
      return [2];
    });
  });
};
function we() {
  window.clearInterval(H2), window.clearInterval(oe()), window.removeEventListener("message", pe);
}
function ge(e11) {
  if (void 0 === e11 && (e11 = false), we(), ne(false), e11) {
    var t2 = ie();
    t2 && (t2.close(), re(null));
  }
}
function be() {
  return __awaiter(this, void 0, void 0, function() {
    var e11;
    return __generator(this, function(t2) {
      switch (t2.label) {
        case 0:
          return (e11 = ae()) ? [4, e11.teardown()] : [3, 2];
        case 1:
          t2.sent(), t2.label = 2;
        case 2:
          return [2];
      }
    });
  });
}
function ye(i7) {
  return __awaiter(this, void 0, void 0, function() {
    var e11, o6, s12, u13, a9, c12, f13, l15, b8, y10, S8, I7;
    return __generator(this, function(t2) {
      switch (t2.label) {
        case 0:
          return (e11 = F2(i7.url)) ? (ge(true), [4, be()]) : [2, Promise.reject(b(E, "params.url must be liff url or mini url"))];
        case 1:
          return t2.sent(), re("ios" !== e6() || J() ? window.open("", "liffsubwindow", "width=480, height=640, menubar=no, toolbar=no, scrollbars=yes") : window.open()), o6 = i7.url, s12 = i7.appData, (u13 = new URL(o6)).searchParams.append(U, "true"), [4, ue()];
        case 2:
          return a9 = t2.sent(), u13.searchParams.append(d7, a9.identification.identifier), u13.searchParams.append(u5, a9.identification.cryptoKey), u13.hostname = (function(e12) {
            var t3 = __read(e12.split(".")), i8 = t3[0], o7 = t3.slice(1);
            return __spreadArray(["".concat(i8, "-ext")], __read(o7), false).join(".");
          })(u13.hostname), c12 = u13.toString(), [4, G2(e11)];
        case 3:
          if (f13 = t2.sent(), l15 = f13.origin, b8 = f13.subwindowCommonModule, !(y10 = ie())) throw b(l2);
          if (!b8) return y10.close(), [2];
          !(function(e12) {
            X2 = e12;
          })(l15), a9.listen(he), a9.setData("appData", s12), window.addEventListener("message", pe), t2.label = 4;
        case 4:
          return t2.trys.push([4, 6, , 7]), [4, null === (I7 = i7.onBeforeTransition) || void 0 === I7 ? void 0 : I7.call(i7)];
        case 5:
          return t2.sent(), [3, 7];
        case 6:
          throw S8 = t2.sent(), y10.close(), S8;
        case 7:
          return y10.location.href = c12, C8 = (function(e12, t3) {
            var n6 = ie(), r10 = { type: d };
            return t3 && (r10.message = JSON.stringify(t3)), window.setInterval(function() {
              null == n6 || n6.postMessage(r10, e12);
            }, F);
          })(l15, s12), Q2 = C8, (function(e12) {
            H2 = e12;
          })(window.setInterval(function() {
            var e12 = ie();
            e12 && e12.closed && (we(), re(null), false === te() && (ne(true), F5(L.CLOSE, {})));
          }, R)), [2];
      }
      var C8;
    });
  });
}
var Se = null;
function Ie(i7) {
  return __awaiter(this, void 0, void 0, function() {
    var o6, s12, u13, a9, c12, f13, l15, m13, v11, h12, w10, g11, y10, S8, I7 = this;
    return __generator(this, function(C8) {
      switch (C8.label) {
        case 0:
          if (o6 = i7.msit, s12 = i7.mstChallenge, u13 = i7.reconnectCount, a9 = void 0 === u13 ? 0 : u13, c12 = function() {
            return __awaiter(I7, void 0, void 0, function() {
              return __generator(this, function(e11) {
                switch (e11.label) {
                  case 0:
                    return [4, (t2 = 1e3, new Promise(function(e12) {
                      return setTimeout(e12, t2);
                    }))];
                  case 1:
                    return e11.sent(), [4, Ie({ msit: o6, mstChallenge: s12, onSuccess: i7.onSuccess, onError: i7.onError, reconnectCount: a9 + 1 })];
                  case 2:
                    return e11.sent(), [2];
                }
                var t2;
              });
            });
          }, f13 = function() {
            for (var e11 = [], t2 = 0; t2 < arguments.length; t2++) e11[t2] = arguments[t2];
            Se = null, i7.onSuccess.apply(i7, __spreadArray([], __read(e11), false));
          }, l15 = function() {
            for (var e11 = [], t2 = 0; t2 < arguments.length; t2++) e11[t2] = arguments[t2];
            Se = null, i7.onError.apply(i7, __spreadArray([], __read(e11), false));
          }, m13 = Date.now(), null === Se && (Se = m13), v11 = m13 - Se, a9 >= 10 || v11 > 6e5) return l15(b(e2, "Failed to connect")), [2];
          C8.label = 1;
        case 1:
          return C8.trys.push([1, 3, , 5]), [4, p6(l7("subWindowSubscribe"), { method: "POST", body: JSON.stringify({ msit: o6, mstChallenge: s12 }) })];
        case 2:
          return h12 = C8.sent(), [3, 5];
        case 3:
          return C8.sent(), [4, c12()];
        case 4:
          return C8.sent(), [2];
        case 5:
          return h12.status >= 500 ? [4, c12()] : [3, 7];
        case 6:
          return C8.sent(), [3, 17];
        case 7:
          return h12.status >= 400 && 500 > h12.status ? [4, Pe(h12)] : [3, 9];
        case 8:
          return g11 = C8.sent(), w10 = g11 ? b(E, g11.errorDetail) : b(e2, "Some error happened in the server"), l15(w10), [3, 17];
        case 9:
          return 200 !== h12.status ? [3, 16] : [4, Pe(h12)];
        case 10:
          if (!(g11 = C8.sent())) return l15(b(e2, "Some error happened in the server")), [2];
          switch (y10 = g11.status, S8 = g11.result, y10) {
            case L.ERROR:
              return [3, 11];
            case L.CLOSE:
            case L.CANCEL:
            case L.SUBMIT:
              return [3, 13];
          }
          return [3, 14];
        case 11:
          return [4, c12()];
        case 12:
          return C8.sent(), [3, 15];
        case 13:
          return f13(y10, S8), [3, 15];
        case 14:
          l15(b(e2, "Some error happened in the server")), C8.label = 15;
        case 15:
          return [3, 17];
        case 16:
          l15(b(e2, "Some error happened in the server")), C8.label = 17;
        case 17:
          return [2];
      }
    });
  });
}
function Pe(n6) {
  return __awaiter(this, void 0, void 0, function() {
    return __generator(this, function(e11) {
      switch (e11.label) {
        case 0:
          return e11.trys.push([0, 2, , 3]), [4, n6.json()];
        case 1:
          return [2, e11.sent()];
        case 2:
          return e11.sent(), [2, null];
        case 3:
          return [2];
      }
    });
  });
}
function Ce(e11) {
  var t2 = {};
  return Object.keys(e11).forEach(function(n6) {
    "closeButtonColor" === n6 ? "white" === e11[n6] ? t2[n6] = "#ffffff" : t2[n6] = "#000000" : t2[n6] = e11[n6];
  }), t2;
}
var Oe = { height: "full", closeButtonPosition: "right", closeButtonColor: "black", closeButtonLabel: "" };
function Le(n6) {
  var r10 = n6.appData, i7 = n6.native, o6 = c4().liffId, s12 = M2(), u13 = F2(n6.url);
  if (!o6) return Promise.reject(b(t, "liffId is invalid"));
  if (!s12) return Promise.reject(b(t, "mst_challenge is invalid"));
  if (!u13) return Promise.reject(b(E, "params.url must be liff url or mini url"));
  var a9 = Object.assign({}, Oe, i7);
  return (function(e11) {
    var t2 = e11.mainLiffId, n7 = e11.subLiffId, r11 = e11.mstChallenge, i8 = e11.appData, o7 = e11.view;
    return t2 && r11 ? f3(l7("subWindowGetMSIT"), { method: "POST", body: JSON.stringify({ mainLiffId: t2, subLiffId: n7, mstChallenge: r11, appData: i8, view: o7 }) }) : Promise.reject(b(E, "no proper argument"));
  })({ mainLiffId: o6, subLiffId: u13, mstChallenge: s12, appData: r10, view: Ce(a9) }).then(function(e11) {
    var t2 = e11.msit;
    return Ie({ msit: t2, mstChallenge: s12, onSuccess: function(e12, t3) {
      F5(e12, t3);
    }, onError: function(e12) {
      F5(L.ERROR, e12);
    } }), t2;
  }).then(function(r11) {
    return (function(n7, r12) {
      return __awaiter(this, void 0, void 0, function() {
        var e11, i8, o7;
        return __generator(this, function(t2) {
          switch (t2.label) {
            case 0:
              return e11 = n7.url, (i8 = new URLSearchParams()).set("msit", r12), [4, null === (o7 = n7.onBeforeTransition) || void 0 === o7 ? void 0 : o7.call(n7)];
            case 1:
              return t2.sent(), location.href = "".concat(p, "?url=").concat(encodeURIComponent(e11), "&").concat(i8.toString()), [2];
          }
        });
      });
    })(n6, r11);
  });
}
function Ee(e11) {
  return k4.subwindowOpen(), u2() ? Le(e11) : ye(e11);
}
function Ne(e11) {
  if (!e11.mst || !e11.status) return Promise.reject(b(E, "no proper argument"));
  var t2 = JSON.stringify(e11);
  return f3(l7("subWindowPost"), { method: "POST", body: t2 });
}
function Te() {
  if (!d4()) throw b(t, "this api can be only called in child window");
}
function je(n6) {
  return void 0 === n6 && (n6 = {}), Te(), u2() ? (function() {
    return __awaiter(this, arguments, void 0, function(e11) {
      var n7, r10;
      return void 0 === e11 && (e11 = {}), __generator(this, function(t2) {
        switch (t2.label) {
          case 0:
            return (n7 = D3()) ? [4, Ne({ mst: n7, status: L.CANCEL, result: e11 })] : [2, Promise.reject(b(t, "mst is invalid"))];
          case 1:
            return r10 = t2.sent(), ne(true), [2, r10];
        }
      });
    });
  })(n6) : (function(e11) {
    return void 0 === e11 && (e11 = {}), ve(L.CANCEL, e11);
  })(n6);
}
function Me(n6) {
  return void 0 === n6 && (n6 = {}), Te(), u2() ? (function() {
    return __awaiter(this, arguments, void 0, function(e11) {
      var n7, r10;
      return void 0 === e11 && (e11 = {}), __generator(this, function(t2) {
        switch (t2.label) {
          case 0:
            return (n7 = D3()) ? [4, Ne({ mst: n7, status: L.SUBMIT, result: e11 })] : [2, Promise.reject(b(t, "mst is invalid"))];
          case 1:
            return r10 = t2.sent(), ne(true), [2, r10];
        }
      });
    });
  })(n6) : (function(e11) {
    return void 0 === e11 && (e11 = {}), ve(L.SUBMIT, e11);
  })(n6);
}
function Be() {
  return Te(), u2() ? (function() {
    return __awaiter(this, void 0, void 0, function() {
      var e11;
      return __generator(this, function(t2) {
        switch (t2.label) {
          case 0:
            return false !== te() ? [3, 2] : (e11 = D3()) ? [4, Ne({ mst: e11, status: L.CLOSE, result: {} })] : [2, Promise.reject(b(t, "mst is invalid"))];
          case 1:
            t2.sent(), t2.label = 2;
          case 2:
            return r8(), [2];
        }
      });
    });
  })() : (function() {
    return __awaiter(this, void 0, void 0, function() {
      var e11;
      return __generator(this, function(t2) {
        return (null == (e11 = ae()) ? void 0 : e11.isReady()) ? (e11.send({ eventName: L.CLOSE }), [2, new Promise(function(e12) {
          setTimeout(function() {
            r8(), e12();
          }, F);
        })]) : (r8(), [2, Promise.resolve()]);
      });
    });
  })();
}
function De() {
  return Te(), (function() {
    var e11, t2 = b2();
    try {
      e11 = t2 ? JSON.parse(t2) : {};
    } catch (n6) {
      e11 = {};
    }
    return Promise.resolve(e11);
  })();
}
function Ae(e11) {
  var t2 = e11.msit, n6 = e11.mstVerifier;
  return t2 && n6 ? f3(l7("subWindowGetMSTByMSIT"), { method: "POST", body: JSON.stringify({ msit: t2, mstVerifier: n6 }) }) : Promise.reject(b(E, "no proper argument"));
}
function Je(e11) {
  var t2 = e11.mst;
  return t2 ? f3(l7("subWindowGetAppData"), { method: "POST", body: JSON.stringify({ mst: t2 }) }) : Promise.reject(b(E, "no proper argument"));
}
var Re = { on: _4, off: q3, open: Ee, cancel: je, submit: Me, close: Be, getAppData: De };
var Ue = (function(e11) {
  function t2() {
    return null !== e11 && e11.apply(this, arguments) || this;
  }
  return __extends(t2, e11), Object.defineProperty(t2.prototype, "name", { get: function() {
    return "subWindow";
  }, enumerable: false, configurable: true }), t2.prototype.install = function() {
    var e12 = this;
    return { on: _4.bind(this), off: q3.bind(this), open: function(t3) {
      return Ee.call(e12, __assign(__assign({}, t3), { onBeforeTransition: void 0 }));
    }, cancel: je.bind(this), submit: Me.bind(this), close: Be.bind(this), getAppData: De.bind(this) };
  }, t2;
})(a);

// node_modules/@liff/verify-id-token/lib/index.es.js
function u7() {
  return __awaiter(this, void 0, void 0, function() {
    return __generator(this, function(e11) {
      switch (e11.label) {
        case 0:
          return [4, f3(l7("certs"))];
        case 1:
          return [2, e11.sent()];
      }
    });
  });
}
function l11(n6, r10, i7) {
  return __awaiter(this, void 0, void 0, function() {
    var e11;
    return __generator(this, function(t2) {
      switch (t2.label) {
        case 0:
          return [4, crypto.subtle.importKey("jwk", n6, { name: "ECDSA", namedCurve: "P-256" }, false, ["verify"])];
        case 1:
          return e11 = t2.sent(), [4, crypto.subtle.verify({ name: "ECDSA", hash: { name: "SHA-256" } }, e11, i7, r10)];
        case 2:
          return [2, t2.sent()];
      }
    });
  });
}
var f6 = 'Invalid "alg" value in ID_TOKEN';
var d8 = "Failed to use Crypto API to verify ID_TOKEN";
var v5 = 'Invalid "kid" value in ID_TOKEN';
var h7 = 'Invalid "iss" value in ID_TOKEN';
var p8 = 'Invalid "aud" value in ID_TOKEN';
var I4 = 'Invalid "exp" value in ID_TOKEN';
var m7 = "Invalid signature in ID_TOKEN";
var w7 = "Invalid payload in ID_TOKEN";
function y7(s12, c12) {
  return __awaiter(this, void 0, void 0, function() {
    var e11, y10, D6, E8, N5, O7, K2, T6, _6, b8, g11, S8, k5, A5, C8, x6;
    return __generator(this, function(t2) {
      switch (t2.label) {
        case 0:
          if (e11 = s12.split("."), y10 = __read(e11, 3), D6 = y10[0], E8 = y10[1], N5 = y10[2], O7 = JSON.parse(d2.decode(D6)), K2 = (function(e12) {
            var t3 = e12.split(".");
            if (3 !== t3.length || t3.some(function(e13) {
              return 0 === e13.length;
            })) return null;
            try {
              return JSON.parse(d2.decodeUnicode(t3[1]));
            } catch (y11) {
              return null;
            }
          })(s12), !K2) throw b(n3, w7);
          return T6 = g2(d2.decode(N5)), _6 = g2("".concat(D6, ".").concat(E8)), [4, u7()];
        case 1:
          if (b8 = t2.sent(), !(g11 = b8.keys.find(function(e12) {
            return e12.kid === O7.kid;
          }))) return [3, 6];
          if (delete g11.alg, "ES256" !== O7.alg) throw b(n3, f6);
          S8 = void 0, t2.label = 2;
        case 2:
          return t2.trys.push([2, 4, , 5]), [4, l11(g11, _6, T6)];
        case 3:
          return S8 = t2.sent(), [3, 5];
        case 4:
          throw k5 = t2.sent(), b(n3, "".concat(d8, ": ").concat(k5));
        case 5:
          if (S8) {
            if (A5 = K2.iss !== "https://access.".concat("line.me"), C8 = K2.aud !== c12, x6 = 1e3 * K2.exp < Date.now(), A5) throw b(n3, h7);
            if (C8) throw b(n3, p8);
            if (x6) throw b(n3, I4);
            return [2, K2];
          }
          throw b(n3, m7);
        case 6:
          throw b(n3, v5);
        case 7:
          return [2];
      }
    });
  });
}

// node_modules/@liff/login/lib/index.es.js
var import_tiny_sha256 = __toESM(require_tiny_sha256());

// node_modules/@liff/hooks/lib/index.es.js
var s7 = function() {
  var e11 = this;
  this.type = "sync", this.fns = /* @__PURE__ */ new Set(), this.on = function(n6) {
    e11.fns.add(n6);
  }, this.call = function() {
    for (var i7, s12, a9 = [], o6 = 0; o6 < arguments.length; o6++) a9[o6] = arguments[o6];
    try {
      for (var l15 = __values(e11.fns), c12 = l15.next(); !c12.done; c12 = l15.next()) c12.value.apply(void 0, __spreadArray([], __read(a9), false));
    } catch (f13) {
      i7 = { error: f13 };
    } finally {
      try {
        c12 && !c12.done && (s12 = l15.return) && s12.call(l15);
      } finally {
        if (i7) throw i7.error;
      }
    }
  };
};
var a6 = function() {
  var s12 = this;
  this.type = "async", this.fns = /* @__PURE__ */ new Set(), this.on = function(n6) {
    s12.fns.add(n6);
  }, this.call = function() {
    for (var a9 = [], o6 = 0; o6 < arguments.length; o6++) a9[o6] = arguments[o6];
    return __awaiter(s12, void 0, void 0, function() {
      var e11, s13, o7, l15, c12, f13;
      return __generator(this, function(i7) {
        switch (i7.label) {
          case 0:
            e11 = [];
            try {
              for (s13 = __values(this.fns), o7 = s13.next(); !o7.done; o7 = s13.next()) l15 = o7.value, e11.push(l15.apply(void 0, __spreadArray([], __read(a9), false)));
            } catch (u13) {
              c12 = { error: u13 };
            } finally {
              try {
                o7 && !o7.done && (f13 = s13.return) && f13.call(s13);
              } finally {
                if (c12) throw c12.error;
              }
            }
            return [4, Promise.all(e11)];
          case 1:
            return i7.sent(), [2];
        }
      });
    });
  };
};

// node_modules/@liff/login/lib/index.es.js
var v6 = function(i7) {
  var o6, r10 = E2(43), d12 = A2((0, import_tiny_sha256.default)(r10)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=/g, ""), _6 = c4();
  if (!_6 || !_6.liffId) throw b(T, "You need to define `liffId` for liff.login()");
  var v11 = { app_id: _6.liffId, state: E2(12), response_type: "code", code_challenge_method: "S256", code_challenge: d12, liff_sdk_version: r4() };
  i7 && i7.redirectUri && (v11.redirect_uri = i7.redirectUri), d4() && !u2() && ((null === (o6 = ae()) || void 0 === o6 ? void 0 : o6.isReady()) ? v11.redirect_uri = window.location.href : v11.disable_auto_login = "true"), Q({ codeVerifier: r10 });
  var w10 = l7("authorize") + "?" + L2.stringify(v11);
  i.debug("[Redirect] ".concat(w10)), window.location.href = w10;
};
var w8 = (function(e11) {
  function t2() {
    var i7 = e11.apply(this, __spreadArray([], __read(arguments), false)) || this;
    return i7.hooks = { before: new s7() }, i7;
  }
  return __extends(t2, e11), Object.defineProperty(t2.prototype, "name", { get: function() {
    return "login";
  }, enumerable: false, configurable: true }), t2.prototype.install = function() {
    return this._login.bind(this);
  }, t2.prototype._login = function(i7) {
    this.hooks.before.call(i7), v6(i7);
  }, t2;
})(a);

// node_modules/@liff/i18n/lib/index.es.js
var u8;
var c7 = "undefined" == typeof navigator ? "en" : null !== (u8 = navigator.language) && void 0 !== u8 ? u8 : "en";
var f7 = null;
var p9 = false;
function d9(n6) {
  return __awaiter(this, void 0, void 0, function() {
    return __generator(this, function(t2) {
      switch (t2.label) {
        case 0:
          return c7 = n6, [4, h9()];
        case 1:
          return t2.sent(), [2];
      }
    });
  });
}
function h9() {
  return __awaiter(this, void 0, void 0, function() {
    var n6, t2, r10, i7;
    return __generator(this, function(e11) {
      switch (e11.label) {
        case 0:
          return e11.trys.push([0, , 3, 4]), n6 = new AbortController(), [4, D2(f3("".concat("https://liffsdk.line-scdn.net/xlt/manifest.json"), { method: "GET", headers: { Accept: "application/json" }, signal: n6.signal }), 5e3, n6)];
        case 1:
          return t2 = e11.sent(), r10 = "".concat(c7), !t2.languages[r10] && c7.includes("-") && (r10 = c7.split("-")[0]), t2.languages[r10] || (r10 = "en"), i7 = new AbortController(), [4, D2(f3("".concat("https://liffsdk.line-scdn.net/xlt", "/").concat(t2.languages[r10]), { method: "GET", headers: { Accept: "application/json" }, signal: i7.signal }), 5e3, i7)];
        case 2:
          return f7 = e11.sent(), [3, 4];
        case 3:
          return p9 = true, [7];
        case 4:
          return [2];
      }
    });
  });
}
function g7(n6) {
  if (null === f7) {
    if (p9) return n6;
    throw b(I, "please call xlt after liff.init");
  }
  return f7[n6];
}
var m8 = (function(r10) {
  function i7() {
    return null !== r10 && r10.apply(this, arguments) || this;
  }
  return __extends(i7, r10), Object.defineProperty(i7.prototype, "name", { get: function() {
    return "i18n";
  }, enumerable: false, configurable: true }), i7.prototype.install = function(n6) {
    return n6.internalHooks.init.beforeFinished(this.beforeInitFinished.bind(this)), { setLang: d9 };
  }, i7.prototype.beforeInitFinished = function() {
    return __awaiter(this, void 0, void 0, function() {
      var n6;
      return __generator(this, function(t2) {
        switch (t2.label) {
          case 0:
            return t2.trys.push([0, 2, , 3]), [4, h9()];
          case 1:
            return t2.sent(), [3, 3];
          case 2:
            return n6 = t2.sent(), i.warn("[LIFF I18n] failed to load XLT data, falling back to raw keys", n6), [3, 3];
          case 3:
            return [2];
        }
      });
    });
  }, i7;
})(a);
var b5 = new m8();

// node_modules/@liff/init/lib/index.es.js
var Le2 = { iconColor: "#111111", statusBarColor: "BLACK", titleTextColor: "#111111", titleSubtextColor: "#B7B7B7", titleButtonColor: "#111111", titleBackgroundColor: "#FFFFFF", progressBarColor: "#06C755", progressBackgroundColor: "#FFFFFF", titleButtonAreaBackgroundColor: "#1FFFFFFF", titleButtonAreaBorderColor: "#26000000", baseBackgroundColor: "#FFFFFF", baseTextColor: "#000000", lightButtonBorderColor: "rgba(0, 0, 0, 0.15)" };
var Ae2 = { iconColor: "#FFFFFF", statusBarColor: "WHITE", titleTextColor: "#FFFFFF", titleSubtextColor: "#949494", titleButtonColor: "#FFFFFF", titleBackgroundColor: "#111111", progressBarColor: "#06C755", progressBackgroundColor: "#111111", titleButtonAreaBackgroundColor: "#1FFFFFFF", titleButtonAreaBorderColor: "#26000000", baseBackgroundColor: "#000000", baseTextColor: "#FFFFFF", lightButtonBorderColor: "rgba(255, 255, 255, 0.5)" };
function Te2() {
  var e11;
  Pe2("color-scheme", ((null == (e11 = E3()) ? void 0 : e11.menuColorSetting) || { adaptableColorSchemes: ["light"] }).adaptableColorSchemes.join(" "));
  var t2 = window.matchMedia("(prefers-color-scheme: dark)");
  Ee2({ matches: null == t2 ? void 0 : t2.matches, media: null == t2 ? void 0 : t2.media }), t2.addEventListener ? t2.addEventListener("change", Ee2) : t2.addListener && t2.addListener(Ee2);
}
function Ee2(t2) {
  var r10 = E3(), n6 = (null == r10 ? void 0 : r10.menuColorSetting) || { adaptableColorSchemes: ["light"], lightModeColor: Le2, darkModeColor: Ae2 }, o6 = n6.adaptableColorSchemes, i7 = n6.lightModeColor, a9 = n6.darkModeColor, c12 = o6.includes("dark");
  t2.matches && c12 ? Ue2(__assign(__assign({}, Ae2), a9)) : Ue2(__assign(__assign({}, Le2), i7));
}
function Ue2(e11) {
  var t2 = e11.iconColor, r10 = e11.statusBarColor, n6 = e11.titleTextColor, o6 = e11.titleSubtextColor, i7 = e11.titleButtonColor, a9 = e11.titleBackgroundColor, c12 = e11.progressBarColor, s12 = e11.progressBackgroundColor, l15 = e11.titleButtonAreaBackgroundColor, d12 = e11.titleButtonAreaBorderColor, h12 = e11.baseBackgroundColor, p13 = e11.baseTextColor, m13 = e11.lightButtonBorderColor;
  Pe2("--liff-base-background-color", h12), Pe2("--liff-base-text-color", p13), Pe2("--liff-base-background-rgb-color", h(h12)), Pe2("--liff-base-text-rgb-color", h(p13)), Pe2("--liff-light-button-border-color", m13), Pe2("--liff-title-text-color", n6), Pe2("--liff-title-background-color", a9), Pe2("--liff-title-button-color", i7), Pe2("--liff-icon-color", t2), Pe2("--liff-status-bar-color", r10), Pe2("--liff-title-subtext-color", o6), Pe2("--liff-progress-bar-color", c12), Pe2("--liff-progress-background-color", s12), Pe2("--liff-title-button-area-background-color", l3(l15)), Pe2("--liff-title-button-area-border-color", l3(d12));
}
function Pe2(e11, t2) {
  document.documentElement.style.setProperty(e11, t2);
}
var Ne2 = { addToHomeScreen: function(e11) {
  if (!new o3(e11).invoke("addToHomeScreen")) throw b(i3, "No permission for liff.addToHomeScreen()");
}, scanCode: function(e11) {
  if (!new o3(e11).invoke("scanCode")) return Promise.reject(b(i3, "No permission for liff.scanCode()"));
}, getAdvertisingId: function(e11) {
  if (!new o3(e11).invoke("getAdvertisingId")) return Promise.reject(b(i3, "No permission for liff.getAdvertisingId()"));
}, initPlugins: function() {
} };
function Oe2(e11) {
  return __awaiter(this, void 0, void 0, function() {
    var t2, n6;
    return __generator(this, function(r10) {
      switch (r10.label) {
        case 0:
          return r10.trys.push([0, 2, , 3]), [4, h4()];
        case 1:
          return (t2 = r10.sent()) ? (t2.install(e11, Ne2), [3, 3]) : [2];
        case 2:
          return n6 = r10.sent(), i.warn("[LIFF Init] failed to load legacy extensions, related APIs will be unavailable", n6), [3, 3];
        case 3:
          return [2];
      }
    });
  });
}
function De2(e11) {
  var t2 = e11.split(".");
  if (t2[1]) try {
    var r10 = t2[1].replace(/-/g, "+").replace(/_/g, "/");
    return JSON.parse(window.atob(r10));
  } catch (n6) {
    return null;
  }
  return null;
}
function We(e11) {
  var t2 = e11.pathname, r10 = e11.query, n6 = r10 ? "?".concat(L2.stringify(r10)) : "", o6 = "".concat("liff://").concat(t2).concat(n6);
  location.href = o6;
}
var Me2 = null;
function Re2() {
  "boolean" == typeof Me2 && i.warn("liff.init is not expected to be called more than once"), Me2 = !!O3() || !(!u2() || L2.parse(window.location.hash).feature_token || w2()) && (P2(true), true);
}
function je2() {
  return Boolean(Me2);
}
function He(e11, n6) {
  return __awaiter(this, void 0, void 0, function() {
    var t2;
    return __generator(this, function(r10) {
      switch (r10.label) {
        case 0:
          return (t2 = D3()) ? [2, t2] : e11 && n6 ? [4, Ae({ msit: e11, mstVerifier: n6 })] : [3, 2];
        case 1:
          return [2, r10.sent().mst];
        case 2:
          return [2, null];
      }
    });
  });
}
function Ve(e11) {
  return f3("".concat(l7("apps"), "/").concat(e11, "/featureToken"));
}
function qe(e11) {
  return __awaiter(this, void 0, void 0, function() {
    var t2, o6, i7, a9;
    return __generator(this, function(r10) {
      switch (r10.label) {
        case 0:
          return t2 = L2.parse(window.location.hash), o6 = (function(e12) {
            for (var t3, r11, o7 = [], i8 = 1; i8 < arguments.length; i8++) o7[i8 - 1] = arguments[i8];
            var a10 = function(t4) {
              Object.keys(t4).filter(function(e13) {
                return null !== t4[e13] && void 0 !== t4[e13];
              }).forEach(function(r12) {
                e12[r12] = t4[r12];
              });
            };
            try {
              for (var c12 = __values(o7), s12 = c12.next(); !s12.done; s12 = c12.next()) a10(s12.value);
            } catch (l15) {
              t3 = { error: l15 };
            } finally {
              try {
                s12 && !s12.done && (r11 = c12.return) && r11.call(c12);
              } finally {
                if (t3) throw t3.error;
              }
            }
            return e12;
          })({ access_token: x2(), context_token: K(), feature_token: w2(), id_token: X(), client_id: j2(), mst_challenge: M2(), mst_verifier: h2(), msit: v2() }, t2), je2() ? e3() ? [4, Ve(e11)] : [3, 2] : [3, 3];
        case 1:
          i7 = r10.sent().featureToken, o6.feature_token || (o6.feature_token = i7), r10.label = 2;
        case 2:
          (a9 = R2(e11)) && (o6.client_id = a9), r10.label = 3;
        case 3:
          return [2, o6];
      }
    });
  });
}
function Je2(e11) {
  if (e11.persisted && T4("multipleLiffTransition")) if ("ios" === e6()) window.location.reload();
  else {
    var t2 = c4().liffId, r10 = w2();
    if (!t2) throw b(I, "Invalid LIFF ID.");
    if (!r10) throw b(i3, "Invalid featureToken for client features");
    We({ pathname: "app/".concat(t2), query: { feature_token: r10 } });
  }
}
function ze(e11) {
  return __awaiter(this, void 0, void 0, function() {
    var t2, n6, o6, i7, a9, c12, s12, f13, u13, p13, w10, g11, k5, F7, C8, y10, I7, B4, _6;
    return __generator(this, function(r10) {
      switch (r10.label) {
        case 0:
          return [4, new Promise(function(e12) {
            var t3 = r5();
            if (!t3 || p2(t3, "9.5.0") < 0) e12();
            else if (window._liff && window._liff.features) e12();
            else {
              i.debug("cannot find window._liff.features, listen to ready event");
              var r11 = function() {
                i.debug("ready event is fired"), u6("ready", r11), e12();
              };
              s6("ready", r11);
            }
          })];
        case 1:
          return r10.sent(), Re2(), [4, qe(e11.liffId)];
        case 2:
          if (t2 = r10.sent(), n6 = t2.access_token, o6 = t2.context_token, i7 = t2.feature_token, a9 = t2.id_token, c12 = t2.client_id, s12 = t2.mst_verifier, f13 = t2.mst_challenge, u13 = t2.msit, o6) {
            if ("string" != typeof o6) throw b(I, "Cannot get context token, perhaps there is an incorrect parameter in permanent link");
            I3(De2(o6));
          }
          if (void 0 !== (null === (B4 = E3()) || void 0 === B4 ? void 0 : B4.liffId) && (null === (_6 = E3()) || void 0 === _6 ? void 0 : _6.liffId) !== e11.liffId) throw b(I, "Invalid LIFF ID");
          return !d4() && i7 && (!(function(e12, t3) {
            T4("multipleLiffTransition") && We({ pathname: "app/".concat(e12), query: { feature_token: t3 } });
          })(e11.liffId, i7), je2() && U3(i7)), f13 && R3(f13), s12 && A3(s12), c12 && F3(c12), u13 && C3(u13), window.addEventListener("pageshow", Je2), e3() ? [3, 5] : i7 && n6 ? [3, 5] : je2() ? (p13 = P(location.href, { "liff.hback": "2" }), v6({ redirectUri: p13 }), [4, new Promise(function() {
          })]) : [3, 4];
        case 3:
          r10.sent(), r10.label = 4;
        case 4:
          throw v6(), b(I, "Failed to parse feature_token or access_token");
        case 5:
          return n6 && i7 ? [4, d6(n6)] : [3, 7];
        case 6:
          if (w10 = r10.sent(), g11 = w10.client_id, k5 = w10.expires_in, F7 = R2(e11.liffId), g11 !== F7) throw v6(), b(I, "Failed to verify access_token");
          U3(i7), q2(new Date(Date.now() + 1e3 * k5)), B2(n6), r10.label = 7;
        case 7:
          return [4, He(u13, s12)];
        case 8:
          return (C8 = r10.sent()) ? (L3(C8), [4, Je({ mst: C8 })]) : [3, 10];
        case 9:
          (y10 = r10.sent().data) && N2(JSON.stringify(y10)), r10.label = 10;
        case 10:
          return a9 && !X() && G(a9), a9 && c12 && !Z() ? [4, y7(a9, c12)] : [3, 12];
        case 11:
          (I7 = r10.sent()) && $2(I7), r10.label = 12;
        case 12:
          return [2];
      }
    });
  });
}
function Ke(e11) {
  return __awaiter(this, void 0, void 0, function() {
    var t2, n6, o6, i7, a9, c12, s12;
    return __generator(this, function(r10) {
      switch (r10.label) {
        case 0:
          return t2 = l7("apps"), n6 = "".concat(t2, "/").concat(e11, "/contextToken"), o6 = x2(), i7 = { "Content-Type": "application/json", Accept: "application/json" }, o6 && (i7.Authorization = "Bearer ".concat(o6)), [4, f3(n6, { headers: i7 })];
        case 1:
          if (a9 = r10.sent(), !(c12 = a9.contextToken)) throw b(I, "Can not get context from server.");
          if (!(s12 = De2(c12))) throw b(I, "Invalid context token.");
          return [2, s12];
      }
    });
  });
}
function Ge() {
  return __awaiter(this, void 0, void 0, function() {
    var e11, t2;
    return __generator(this, function(r10) {
      switch (r10.label) {
        case 0:
          if (!(e11 = c4().liffId)) throw b(I, "Invalid LIFF ID.");
          return [4, Ke(e11)];
        case 1:
          return t2 = r10.sent(), I3(t2), [2];
      }
    });
  });
}
function Qe(e11) {
  return __awaiter(this, void 0, void 0, function() {
    var n6, o6, i7, a9 = this;
    return __generator(this, function(c12) {
      switch (c12.label) {
        case 0:
          n6 = function() {
            return __awaiter(a9, void 0, void 0, function() {
              var t2, n7, o7, i8, a10, c13;
              return __generator(this, function(r10) {
                switch (r10.label) {
                  case 0:
                    return [4, (s12 = c4(), l15 = L2.parse(window.location.search), f13 = J2(), u13 = { grant_type: "authorization_code", client_id: l15.liffClientId, appId: s12.liffId, code: l15.code, code_verifier: f13.codeVerifier, redirect_uri: s12.redirectUri || l15.liffRedirectUri, id_token_key_type: "JWK" }, d12 = L2.stringify(u13), f3(l7("token"), { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8" }, body: d12 }))];
                  case 1:
                    return t2 = r10.sent(), n7 = t2.access_token, o7 = t2.id_token, i8 = t2.expires_in, F3(e11), B2(n7), q2(new Date(Date.now() + 1e3 * i8)), W2(), o7 ? (G(o7), [4, y7(o7, e11)]) : [3, 3];
                  case 2:
                    (a10 = r10.sent()) && $2(a10), r10.label = 3;
                  case 3:
                    return (c13 = L2.parse(location.hash).context_token) ? (I3(De2(c13)), [3, 6]) : [3, 4];
                  case 4:
                    return [4, Ge()];
                  case 5:
                    r10.sent(), r10.label = 6;
                  case 6:
                    return [2];
                }
                var s12, l15, f13, u13, d12;
              });
            });
          }, c12.label = 1;
        case 1:
          return c12.trys.push([1, 3, , 4]), [4, n6()];
        case 2:
          return c12.sent(), [3, 4];
        case 3:
          throw o6 = c12.sent(), i7 = o6, W2(), i7;
        case 4:
          return [2];
      }
    });
  });
}
function Xe() {
  return __awaiter(this, void 0, void 0, function() {
    var e11, n6, o6, i7, a9, c12, s12 = this;
    return __generator(this, function(f13) {
      switch (f13.label) {
        case 0:
          return (n6 = ae()) ? [3, 2] : [4, ue(h6.SUB)];
        case 1:
          n6 = f13.sent(), f13.label = 2;
        case 2:
          return (e11 = n6).isReady() ? (o6 = E2(8), [4, e11.getData("appData")]) : [3, 8];
        case 3:
          return i7 = f13.sent(), a9 = i7.eventName, c12 = i7.data, a9 !== l8.NOT_FOUND ? [3, 6] : [4, e11.teardown()];
        case 4:
          return f13.sent(), [4, Xe()];
        case 5:
          return [2, f13.sent()];
        case 6:
          c12 && N2(JSON.stringify(c12)), f13.label = 7;
        case 7:
          return e11.listen(function(n7) {
            return __awaiter(s12, void 0, void 0, function() {
              var t2, i8;
              return __generator(this, function(r10) {
                return t2 = n7.context, i8 = t2.data, t2.eventName === L.INIT && (null == i8 ? void 0 : i8.subWindowId) !== o6 && r8(), t2.eventName !== L.CANCEL && t2.eventName !== L.SUBMIT || e11.teardown(), [2];
              });
            });
          }), e3() && e11.send({ eventName: L.INIT, data: { subWindowId: o6, hasOpener: !!window.opener } }), [3, 10];
        case 8:
          return me() ? [3, 10] : [4, new Promise(function(e12) {
            window.addEventListener("message", /* @__PURE__ */ (function(e13) {
              return function t2(r10) {
                var n7 = r10.data, o7 = r10.source, i8 = r10.origin;
                if (n7) {
                  var a10 = n7.type, c13 = n7.message;
                  a10 === d && (window.removeEventListener("message", t2), c13 && N2(c13), de(i8), o7 && o7.postMessage && o7.postMessage({ status: d }, i8), e13());
                }
              };
            })(e12));
          })];
        case 9:
          return [2, f13.sent()];
        case 10:
          return [2];
      }
    });
  });
}
var Ye = new ((function() {
  function e11() {
    var e12 = this;
    this.getAndValidateContext = function() {
      var e13 = E3();
      if (!e13) throw b(I, "Could not get Context from server.");
      if (!e13.endpointUrl) throw b(I, "Could not get endpointUrl from server.");
      if (!e13.permanentLinkPattern) throw b(I, "Could not get permanentLinkPattern from server.");
      return e13;
    }, this.decodeState = function(t2) {
      var r10 = e12.getAndValidateContext();
      t2 = t2.replace(/\n/g, "%0D%0A");
      var n6 = e12.hasTrailingSlash(r10.endpointUrl) || e12.hasTrailingSlash(t2), o6 = new URL(r10.endpointUrl), i7 = o6.origin, a9 = o6.pathname, c12 = o6.search, s12 = new URL("".concat(i7).concat(e12.attachSlashAtStart(t2))), l15 = s12.pathname, f13 = s12.search, u13 = s12.hash, d12 = "".concat(c12).concat(c12 ? f13.replace(/\?/g, "&") : f13), h12 = "".concat(a9).concat(e12.attachSlashAtStart(l15)).replace("//", "/");
      return (h12 = e12.attachSlashAtStart("".concat(h12))).endsWith("/") && !n6 && (h12 = h12.substring(0, h12.length - 1)), "".concat(i7).concat(h12).concat(d12).concat(u13).replace(/%0D%0A/g, "\n");
    };
  }
  return e11.prototype.attachSlashAtStart = function(e12) {
    return "".concat(e12 && e12.length > 0 && !e12.startsWith("/") ? "/" : "").concat(e12);
  }, e11.prototype.hasTrailingSlash = function(e12) {
    var t2 = e12.indexOf("?"), r10 = e12.indexOf("#"), n6 = -1;
    return (n6 = -1 === t2 && -1 === r10 ? e12.length : -1 === t2 ? r10 : -1 === r10 ? t2 : Math.min(t2, r10)) > 0 && "/" === e12[n6 - 1];
  }, e11.prototype.invoke = function() {
    return __awaiter(this, void 0, void 0, function() {
      var e12, t2, n6, o6, i7;
      return __generator(this, function(r10) {
        switch (r10.label) {
          case 0:
            if (e12 = L2.parse(window.location.search), "string" != typeof (t2 = e12["liff.state"])) return [2];
            r10.label = 1;
          case 1:
            return r10.trys.push([1, 4, , 5]), n6 = location.href, (o6 = this.decodeState(t2)) === n6 ? [3, 3] : (e12["liff.hback"] ? location.replace(P(o6, { "liff.hback": e12["liff.hback"] })) : location.replace(o6), [4, new Promise(function() {
            })]);
          case 2:
            r10.sent(), r10.label = 3;
          case 3:
            return [3, 5];
          case 4:
            if ((i7 = r10.sent()).code === I) throw i7;
            return i.debug(i7), [3, 5];
          case 5:
            return [2];
        }
      });
    });
  }, e11;
})())();
function Ze(e11, n6) {
  return __awaiter(this, void 0, void 0, function() {
    var t2, o6;
    return __generator(this, function(r10) {
      switch (r10.label) {
        case 0:
          if (!e11.liffId) throw b(T, "liffId is necessary for liff.init()");
          return l4(e11), !u2() && e3() && (z2() || o4()), t2 = L2.parse(window.location.search), !d4() || u2() ? [3, 2] : [4, Xe()];
        case 1:
          r10.sent(), r10.label = 2;
        case 2:
          if (t2.error && t2.liffOAuth2Error) throw c12 = t2.error, s12 = t2.error_description, f13 = s12.replace(/\+/g, " "), u13 = "".concat(c12, ": ").concat(f13), b(I, u13);
          return i7 = t2.code, a9 = J2(), Boolean(i7 && !e3() && a9 && a9.codeVerifier) ? [4, Qe(t2.liffClientId)] : [3, 4];
        case 3:
          r10.sent(), r10.label = 4;
        case 4:
          return u2() ? [4, ze(e11)] : [3, 6];
        case 5:
          return r10.sent(), [3, 8];
        case 6:
          return e3() ? [3, 8] : [4, Ge()];
        case 7:
          r10.sent(), r10.label = 8;
        case 8:
          return [4, Ye.invoke()];
        case 9:
          if (r10.sent(), o6 = E3()) try {
            b3(location.href, o6.endpointUrl);
          } catch (h12) {
            i.warn("liff.init() was called with a current URL that is not related to the endpoint URL.\n".concat(location.href, " is not under ").concat(o6.endpointUrl));
          }
          return [4, n6()];
        case 10:
          return r10.sent(), k2(window.location.href), [2];
      }
      var i7, a9, c12, s12, f13, u13;
    });
  });
}
var $e = function(e11, t2) {
  return new Promise(function(r10, n6) {
    if (e11) {
      var o6 = document.createElement("script");
      o6.type = "module", o6.onload = function() {
        r10();
      }, o6.src = e11, document.head.appendChild(o6);
    } else n6(b(T, t2));
  });
};
var et = function(e11) {
  var t2 = "https://static.line-scdn.net/lui/edge/versions/1.13.0/lui-alert.js";
  return t2 && e11 && (t2 = t2.replace(/\d{1,2}\.\d{1,2}\.\d{1,3}/, e11)), $e(t2, "LUI_ALERT_URL is not defined");
};
var tt = "liffAlert";
var rt = function() {
  return __awaiter(void 0, void 0, void 0, function() {
    var e11;
    return __generator(this, function(t2) {
      switch (t2.label) {
        case 0:
          return e11 = (function() {
            var e12, t3 = document.querySelector('script[src*="luivendor.js"]');
            if (t3 && (null === (e12 = t3.src.match(/\d{1,2}\.\d{1,2}\.\d{1,3}/g)) || void 0 === e12 ? void 0 : e12.length)) return t3.src.match(/\d{1,2}\.\d{1,2}\.\d{1,3}/g)[0];
          })(), e11 ? [3, 2] : [4, $e("https://static.line-scdn.net/lui/edge/versions/1.13.0/luivendor.js", "LUI_VENDOR_URL is not defined")];
        case 1:
          t2.sent(), t2.label = 2;
        case 2:
          return [4, et(e11)];
        case 3:
          return t2.sent(), [4, (r10 = E2(6), new Promise(function() {
            var e12 = document.createElement("div");
            e12.innerHTML = '<lui-alert id="'.concat(tt, "-").concat(r10, '" shown title="').concat(g7("alert.android.extBrowser.autoLoginWorkaround.title"), '" message="').concat(g7("alert.android.extBrowser.autoLoginWorkaround.desc"), '" button="').concat(g7("alert.android.extBrowser.autoLoginWorkaround.button.text"), '"></lui-alert>'), document.body.appendChild(e12);
            var t3 = document.getElementById("".concat(tt, "-").concat(r10));
            t3 && t3.addEventListener("lui-button-click", function() {
              var e13 = window.open(P(window.location.href, { liffIsEscapedFromApp: "true" }), "_blank");
              e13 && (e13.location.href = P(window.location.href, { liffIsEscapedFromApp: "true" }), window.close());
            });
          }))];
        case 4:
          return t2.sent(), [2];
      }
      var r10;
    });
  });
};
var nt = function(e11) {
  try {
    return new URL(e11).searchParams.get("lineAppVersion");
  } catch (t2) {
    return null;
  }
};
function ot() {
  return __awaiter(this, void 0, void 0, function() {
    var e11, t2, n6;
    return __generator(this, function(r10) {
      switch (r10.label) {
        case 0:
          return e11 = null !== (n6 = nt(window.location.href)) && void 0 !== n6 ? n6 : nt(window.document.referrer), !!e11 && p2(e11, "13.10.0") >= 0 ? [2] : u2() || "android" !== e6() || (t2 = L2.parse(window.location.search))[d7] || t2.liffIsEscapedFromApp ? [2] : t2.liffClientId && document.referrer.includes("access.".concat("line.me")) ? (window.location.href = P(window.location.href, { liffIsEscapedFromApp: "true" }), [2]) : t2.liffClientId && document.referrer.includes("android-app://") ? [4, rt()] : [3, 2];
        case 1:
          r10.sent(), r10.label = 2;
        case 2:
          return t2.liffClientId && "" === document.referrer && 1 === window.history.length ? [4, rt()] : [3, 4];
        case 3:
          r10.sent(), r10.label = 4;
        case 4:
          return !document.referrer.includes("liffClientId") || document.referrer.includes("liffIsEscapedFromApp") ? [3, 6] : [4, rt()];
        case 5:
          r10.sent(), r10.label = 6;
        case 6:
          return [2];
      }
    });
  });
}
var it = (function(e11) {
  function n6() {
    var t2 = e11.apply(this, __spreadArray([], __read(arguments), false)) || this;
    return t2.hooks = { before: new a6(), after: new a6() }, t2.internalHooks = { beforeFinished: new a6(), beforeSuccess: new a6(), error: new a6() }, t2;
  }
  return __extends(n6, e11), Object.defineProperty(n6.prototype, "name", { get: function() {
    return "init";
  }, enumerable: false, configurable: true }), n6.prototype.install = function(e12) {
    var t2 = e12.liff;
    return this.liffForWindow = t2, this.init.bind(this);
  }, n6.prototype.init = function(e12, n7, o6) {
    return __awaiter(this, void 0, void 0, function() {
      var t2;
      return __generator(this, function(r10) {
        switch (r10.label) {
          case 0:
            return [4, this.hooks.before.call()];
          case 1:
            r10.sent(), i7 = this.liffForWindow, window && !window.liff && (window.liff = i7), r10.label = 2;
          case 2:
            return r10.trys.push([2, 9, , 11]), [4, Promise.all([Oe2(this.liffForWindow), Ze(e12, this.internalHooks.beforeFinished.call)])];
          case 3:
            return r10.sent(), Te2(), [4, this.internalHooks.beforeSuccess.call()];
          case 4:
            return r10.sent(), !e12.withLoginOnExternalBrowser || e3() ? [3, 6] : (v6(), [4, new Promise(function() {
            })]);
          case 5:
            r10.sent(), r10.label = 6;
          case 6:
            return [4, ot()];
          case 7:
            return r10.sent(), [4, this.hooks.after.call()];
          case 8:
            return r10.sent(), "function" == typeof n7 && n7(), e(), [3, 11];
          case 9:
            return t2 = r10.sent(), [4, this.internalHooks.error.call(t2)];
          case 10:
            throw r10.sent(), "function" == typeof o6 && o6(t2), t2;
          case 11:
            return [2];
        }
        var i7;
      });
    });
  }, n6;
})(a);

// node_modules/@liff/get-origins/lib/index.es.js
function e9() {
  return { liffApp: "https://liff.".concat("line.me"), liffServer: "https://api.".concat("line.me"), miniApp: "https://miniapp.".concat("line.me") };
}
var i5 = (function(n6) {
  function i7() {
    return null !== n6 && n6.apply(this, arguments) || this;
  }
  return __extends(i7, n6), Object.defineProperty(i7.prototype, "name", { get: function() {
    return "getOrigins";
  }, enumerable: false, configurable: true }), i7.prototype.install = function() {
    return function() {
      return e9();
    };
  }, i7;
})(a);

// node_modules/@liff/get-language/lib/index.es.js
function r9() {
  return navigator.language;
}
var e10 = (function(n6) {
  function e11() {
    return null !== n6 && n6.apply(this, arguments) || this;
  }
  return __extends(e11, n6), Object.defineProperty(e11.prototype, "name", { get: function() {
    return "getLanguage";
  }, enumerable: false, configurable: true }), e11.prototype.install = function() {
    return function() {
      return r9();
    };
  }, e11;
})(a);

// node_modules/@liff/get-app-language/lib/index.es.js
function f8() {
  var r10 = r5();
  if (!r10 || !u2() || "ios" !== e6()) return navigator.language;
  if (p2(r10, "14.11.0") >= 0) {
    var t2 = window.prompt("LIFF:GET_APP_LANGUAGE");
    if (t2) return t2;
  }
  return navigator.language;
}
var u9 = (function(t2) {
  function i7() {
    return null !== t2 && t2.apply(this, arguments) || this;
  }
  return __extends(i7, t2), Object.defineProperty(i7.prototype, "name", { get: function() {
    return "getAppLanguage";
  }, enumerable: false, configurable: true }), i7.prototype.install = function() {
    return function() {
      return f8();
    };
  }, i7;
})(a);

// node_modules/@liff/permission/lib/index.es.js
function S5(r10) {
  return __awaiter(this, void 0, void 0, function() {
    var e11, i7, o6, u13, l15, h12, v11;
    return __generator(this, function(t2) {
      switch (t2.label) {
        case 0:
          return (function(e12) {
            if (!k.includes(e12)) throw b(E, "Unexpected permission name.");
            var t3 = E3();
            return !!(null == t3 ? void 0 : t3.scope.includes(e12));
          })(r10) ? (e11 = x2()) ? [4, d6(e11)] : [3, 2] : [2, { state: "unavailable" }];
        case 1:
          i7 = t2.sent(), o6 = unescape(i7.scope).split(" ");
          try {
            for (u13 = __values(o6), l15 = u13.next(); !l15.done; l15 = u13.next()) if (l15.value.includes(r10)) return [2, { state: "granted" }];
          } catch (m13) {
            h12 = { error: m13 };
          } finally {
            try {
              l15 && !l15.done && (v11 = u13.return) && v11.call(u13);
            } finally {
              if (h12) throw h12.error;
            }
          }
          return [2, { state: "prompt" }];
        case 2:
          throw b(t, "Need access_token for api call, Please login first");
      }
    });
  });
}
function _5() {
  var e11, t2, n6 = E3();
  return !!n6 && ("square_chat" !== n6.type && (T4("skipChannelVerificationScreen") || !u2() && (null === (t2 = null === (e11 = n6.availability) || void 0 === e11 ? void 0 : e11.skipChannelVerificationScreen) || void 0 === t2 ? void 0 : t2.permission)));
}
function q4() {
  var e11 = c4().liffId;
  if (e11) return f3("".concat(l7("unauthorizedPermissions"), "?liffId=").concat(e11), { headers: { "Content-Type": "application/json", Accept: "application/json", Authorization: "Bearer ".concat(x2()) } });
  throw b(t, "liffId is required");
}
var x4;
var E5 = Re.on;
var R4 = Re.off;
var V4 = Re.open;
var z4 = (function() {
  function n6(n7, r10) {
    var i7 = this;
    this.onSubmit = function(n8) {
      return __awaiter(i7, [n8], void 0, function(e11) {
        var n9 = e11.newAccessToken, r11 = e11.newIdToken, i8 = e11.ICA_ERROR;
        return __generator(this, function(e12) {
          return n9 ? this.resolve({ newAccessToken: n9, newIdToken: r11 }) : i8 && this.reject(b(e2, i8)), this.teardown(), [2];
        });
      });
    }, this.onClose = function() {
      return __awaiter(i7, void 0, void 0, function() {
        return __generator(this, function(e11) {
          return this.reject(b(t, "user didn't allow the agreement")), this.teardown(), [2];
        });
      });
    }, this.onCancel = function() {
      return __awaiter(i7, void 0, void 0, function() {
        return __generator(this, function(e11) {
          return this.reject(b(t, "user didn't allow the agreement")), this.teardown(), [2];
        });
      });
    }, this.onError = function(n8) {
      return __awaiter(i7, void 0, void 0, function() {
        return __generator(this, function(e11) {
          return this.reject(n8), this.teardown(), [2];
        });
      });
    }, this.resolve = n7, this.reject = r10, this.setup();
  }
  return n6.prototype.setup = function() {
    E5("submit", this.onSubmit), E5("close", this.onClose), E5("cancel", this.onCancel), E5("error", this.onError);
  }, n6.prototype.teardown = function() {
    R4("submit", this.onSubmit), R4("close", this.onClose), R4("cancel", this.onCancel), R4("error", this.onError), x4 = void 0;
  }, n6.prototype.open = function(e11) {
    var t2 = c4().liffId;
    t2 ? V4({ url: "".concat("https://liff.line.me/1656032314-Xgrw5Pmk"), appData: { liffId: t2, channelId: R2(t2), accessToken: x2() }, onBeforeTransition: e11 }).catch(this.reject) : this.reject(b(t, "liffId is required"));
  }, n6;
})();
function B3() {
  return __awaiter(this, void 0, void 0, function() {
    var n6, r10, i7, o6, s12, c12, a9 = this;
    return __generator(this, function(l15) {
      switch (l15.label) {
        case 0:
          if (!_5()) throw b(i3, "SkipChannelVerificationScreen is unavailable.");
          return x4 && x4.teardown(), n6 = function() {
            return __awaiter(a9, void 0, void 0, function() {
              var e11;
              return __generator(this, function(t2) {
                switch (t2.label) {
                  case 0:
                    return [4, q4()];
                  case 1:
                    if (e11 = t2.sent(), (u2() ? e11 : e11.filter(function(e12) {
                      return "chat_message.write" !== e12;
                    })).length <= 0) throw b(i3, "All permissions have already been approved.");
                    return [2];
                }
              });
            });
          }, [4, new Promise(function(e11, t2) {
            (x4 = new z4(e11, t2)).open(n6);
          })];
        case 1:
          return r10 = l15.sent(), i7 = r10.newAccessToken, o6 = r10.newIdToken, B2(i7), o6 ? (s12 = j2()) ? [4, y7(o6, s12)] : [3, 3] : [3, 3];
        case 2:
          (c12 = l15.sent()) && (G(o6), $2(c12)), l15.label = 3;
        case 3:
          return [2];
      }
    });
  });
}
function F6() {
  return __awaiter(this, void 0, void 0, function() {
    var e11, n6;
    return __generator(this, function(t2) {
      switch (t2.label) {
        case 0:
          if (!(e11 = x2())) throw b(t, "Need access_token for api call, Please login first");
          return [4, d6(e11)];
        case 1:
          return n6 = t2.sent(), [2, decodeURIComponent(n6.scope).split(" ").filter(function(e12) {
            return "" !== e12;
          })];
      }
    });
  });
}
function N3(n6, o6) {
  var s12 = this;
  return function() {
    for (var c12 = [], a9 = 0; a9 < arguments.length; a9++) c12[a9] = arguments[a9];
    return __awaiter(s12, void 0, void 0, function() {
      var e11, s13, a10;
      return __generator(this, function(t2) {
        switch (t2.label) {
          case 0:
            return e11 = (c12.length > 0 ? c12[c12.length - 1] : {}).ignorePermissionCheck, s13 = void 0 !== e11 && e11, [4, S5(o6)];
          case 1:
            if ("unavailable" !== (a10 = t2.sent().state)) return [3, 2];
            throw b(i3, "The permission is not in LIFF app scope.");
          case 2:
            return "prompt" !== a10 || !_5() || s13 || !u2() && "chat_message.write" === o6 ? [3, 4] : [4, B3()];
          case 3:
            return t2.sent(), [3, 5];
          case 4:
            s13 && c12.pop(), t2.label = 5;
          case 5:
            return [4, n6.apply(void 0, __spreadArray([], __read(c12), false))];
          case 6:
            return [2, t2.sent()];
        }
      });
    });
  };
}
var O4 = (function(e11) {
  function t2() {
    return null !== e11 && e11.apply(this, arguments) || this;
  }
  return __extends(t2, e11), Object.defineProperty(t2.prototype, "name", { get: function() {
    return "permission";
  }, enumerable: false, configurable: true }), t2.prototype.install = function() {
    return { query: S5, requestAll: B3, getGrantedAll: F6 };
  }, t2;
})(a);
var U5 = new O4();

// node_modules/@liff/get-profile/lib/index.es.js
function n4() {
  return f3(l7("profile"));
}
var f9 = (function(t2) {
  function e11() {
    return null !== t2 && t2.apply(this, arguments) || this;
  }
  return __extends(e11, t2), Object.defineProperty(e11.prototype, "name", { get: function() {
    return "getProfile";
  }, enumerable: false, configurable: true }), e11.prototype.install = function() {
    return N3(n4, "profile");
  }, e11;
})(a);

// node_modules/@liff/open-window/lib/index.es.js
var a7 = "is_liff_external_open_window";
var p10 = function(n6, i7) {
  return n6 ? "&".concat(n6.split("&").filter(function(n7) {
    return -1 === n7.indexOf(a7);
  }).join("&").concat("".concat(i7 ? "#".concat(i7) : ""))) : "".concat(i7 ? "#".concat(i7) : "");
};
function s8(n6) {
  if (!(function(n7) {
    if (!n7 || "object" != typeof n7) return false;
    var t2 = n7, o6 = t2.url, e11 = t2.external, r10 = __read([typeof o6, typeof e11], 2), f13 = r10[0], l15 = r10[1];
    return "string" === f13 && "" !== o6 && ("undefined" === l15 || "boolean" === l15);
  })(n6)) throw b(E, "Invalid parameters for liff.openWindow()");
  var u13 = r5();
  if (u2()) if (null !== u13 && "ios" === e6() && p2(u13, "9.19") >= 0 || !window._liff.postMessage) {
    var s12 = n6.url, d12 = n6.external, m13 = void 0 !== d12 && d12;
    window.open((function(n7, t2) {
      var o6, e11, r10, f13, l15, c12, u14, s13, d13;
      (function(n8) {
        return -1 !== n8.indexOf("#") && -1 !== n8.indexOf("?") && n8.indexOf("#") < n8.indexOf("?");
      })(n7) || (function(n8) {
        return -1 === n8.indexOf("?") && -1 !== n8.indexOf("#");
      })(n7) ? (u14 = (o6 = __read(n7.split("#"), 2))[0], e11 = o6[1], s13 = (r10 = __read((void 0 === e11 ? "" : e11).split("?"), 2))[0], d13 = r10[1]) : (u14 = (f13 = __read(n7.split("?"), 2))[0], l15 = f13[1], d13 = (c12 = __read((void 0 === l15 ? "" : l15).split("#"), 2))[0], s13 = c12[1]);
      var m14 = p10(d13, s13);
      return "".concat(u14, "?").concat(a7, "=").concat(!!t2).concat(m14);
    })(s12, m13));
  } else w6("openWindow", n6);
  else window.open(n6.url, "_blank");
}
var d10 = (function(i7) {
  function t2() {
    return null !== i7 && i7.apply(this, arguments) || this;
  }
  return __extends(t2, i7), Object.defineProperty(t2.prototype, "name", { get: function() {
    return "openWindow";
  }, enumerable: false, configurable: true }), t2.prototype.install = function() {
    return function(n6) {
      return s8(n6);
    };
  }, t2;
})(a);

// node_modules/@liff/send-messages/lib/index.es.js
var m9 = function(r10) {
  return "object" == typeof r10 && null !== r10 && (function(r11) {
    return "string" == typeof r11 || r11 instanceof String;
  })(r10.type);
};
function p11(r10) {
  return Promise.reject(b(E, r10));
}
function l12(r10) {
  if (!(function(r11) {
    return Array.isArray(r11) && r11.every(m9);
  })(r10)) return p11("Parameter 'messages' must be an array of { type, ... }");
  var e11 = r10.length;
  return e11 < 1 || e11 > 5 ? p11("Number of messages should be in range 1 to ".concat(5, ".")) : f3(l7("message"), { method: "POST", body: JSON.stringify({ messages: r10 }) }).catch(c8);
}
var c8 = function(r10) {
  if ("403" === r10.code) {
    var e11 = "12.0.0" === r5(), o6 = "ios" === e6(), n6 = J();
    e11 && (o6 || n6) && window.alert("LINE\u30A2\u30D7\u30EA\u3092LINE 12.0.1\u4EE5\u964D\u306B\u30A2\u30C3\u30D7\u30C7\u30FC\u30C8\u3057\u3066\u304F\u3060\u3055\u3044\u3002\nPlease update your LINE app to LINE 12.0.1 or later.");
  }
  throw r10;
};
var g8 = (function(e11) {
  function t2() {
    return null !== e11 && e11.apply(this, arguments) || this;
  }
  return __extends(t2, e11), Object.defineProperty(t2.prototype, "name", { get: function() {
    return "sendMessages";
  }, enumerable: false, configurable: true }), t2.prototype.install = function() {
    return N3(l12, "chat_message.write");
  }, t2;
})(a);

// node_modules/@liff/get-friendship/lib/index.es.js
function o5() {
  return f3(l7("friendship"));
}
var f10 = (function(t2) {
  function e11() {
    return null !== t2 && t2.apply(this, arguments) || this;
  }
  return __extends(e11, t2), Object.defineProperty(e11.prototype, "name", { get: function() {
    return "getFriendship";
  }, enumerable: false, configurable: true }), e11.prototype.install = function() {
    return N3(o5, "profile");
  }, e11;
})(a);

// node_modules/@liff/analytics/lib/index.es.js
function I5() {
  return __awaiter(this, void 0, void 0, function() {
    var t2, i7;
    return __generator(this, function(e11) {
      switch (e11.label) {
        case 0:
          if (!e3()) return [3, 6];
          e11.label = 1;
        case 1:
          return e11.trys.push([1, 5, , 6]), (t2 = Z()) && t2.sub ? [2, t2.sub] : [3, 2];
        case 2:
          return [4, n4()];
        case 3:
          if ((i7 = e11.sent()) && i7.userId) return [2, i7.userId];
          e11.label = 4;
        case 4:
          return [3, 6];
        case 5:
          return e11.sent(), i.debug("can't retrieve Mid/Uid because of something wrong"), [3, 6];
        case 6:
          return [2];
      }
    });
  });
}
function b6() {
  return __awaiter(this, void 0, void 0, function() {
    var t2;
    return __generator(this, function(e11) {
      switch (e11.label) {
        case 0:
          return [4, I5()];
        case 1:
          return (t2 = e11.sent()) && "u" === t2.substring(0, 1) ? [2, t2] : [2];
      }
    });
  });
}
var L5 = (function(c12) {
  function p13() {
    var t2 = c12.apply(this, __spreadArray([], __read(arguments), false)) || this;
    return t2.utsExtra = { isLiffSuccessful: false, isLoggedIn: false, id: "", version: "" }, t2.injected = false, t2;
  }
  return __extends(p13, c12), Object.defineProperty(p13, "CUSTOMPLACEID_INIT", { get: function() {
    return "liff.init";
  }, enumerable: false, configurable: true }), Object.defineProperty(p13, "CUSTOMTYPE", { get: function() {
    return "liffSdk";
  }, enumerable: false, configurable: true }), Object.defineProperty(p13, "LiffUtsLoginStatus", { get: function() {
    return { isLoggedIn: 1, isLiffSuccessful: 2 };
  }, enumerable: false, configurable: true }), Object.defineProperty(p13.prototype, "name", { get: function() {
    return "analytics";
  }, enumerable: false, configurable: true }), p13.prototype.install = function(t2) {
    var e11 = t2.liff, i7 = t2.internalHooks;
    this.liffCore = e11, i7.init.beforeFinished(this.beforeInitFinished.bind(this)), i7.init.beforeSuccess(this.beforeInitSuccess.bind(this)), i7.init.error(this.initError.bind(this));
  }, p13.prototype.createDeprecatedUtsProxy = function(t2) {
    return new Proxy(t2, { get: function(t3, e11) {
      var i7 = t3[e11];
      return "function" == typeof i7 ? function() {
        for (var n6 = [], r10 = 0; r10 < arguments.length; r10++) n6[r10] = arguments[r10];
        return i.warn("[LIFF Analytics] ".concat("LIFF Analytics is deprecated and will be removed in a future version. Please migrate to alternative analytics solutions.", " Called method: ").concat(String(e11))), i7.apply(t3, n6);
      } : i7;
    } });
  }, p13.prototype.changeRatioToUTSFormat = function(t2) {
    if (t2 && Number.isFinite(t2)) return Math.round(100 * t2);
  }, p13.prototype.setExtra = function() {
    var t2, e11 = this.utsExtra, i7 = e11.isLiffSuccessful, n6 = e11.isLoggedIn, r10 = e11.id, s12 = e11.version, o6 = (n6 ? p13.LiffUtsLoginStatus.isLoggedIn : 0) | (i7 ? p13.LiffUtsLoginStatus.isLiffSuccessful : 0);
    null === (t2 = this.uts) || void 0 === t2 || t2.setExtra("liff", { id: r10, loginStatus: o6, version: s12 });
  }, p13.prototype.assignUtsExtra = function(t2) {
    Object.assign(this.utsExtra, t2);
  }, p13.prototype.setVersion = function(t2) {
    this.assignUtsExtra({ version: t2 }), i.debug("[LIFFUTS][SDK version] ".concat(t2)), this.setExtra();
  }, p13.prototype.setLiffId = function(t2) {
    this.assignUtsExtra({ id: t2 }), i.debug("[LIFFUTS][LIFFID] ".concat(t2)), this.setExtra();
  }, p13.prototype.setIsLoggedIn = function(t2) {
    this.assignUtsExtra({ isLoggedIn: t2 }), i.debug("[LIFFUTS][isLoggedIn] ".concat(t2)), this.setExtra();
  }, p13.prototype.sendLiffInit = function() {
    var t2;
    i.debug("[LIFFUTS][sendCustom] liff.init"), null === (t2 = this.uts) || void 0 === t2 || t2.sendCustom({ type: p13.CUSTOMTYPE, params: { placeId: p13.CUSTOMPLACEID_INIT } });
  }, p13.prototype.setIsLiffSuccessful = function(t2) {
    this.assignUtsExtra({ isLiffSuccessful: t2 }), i.debug("[LIFFUTS][isLiffInitSuccessful] ".concat(t2)), this.setExtra();
  }, p13.prototype.prepareReferrer = function(t2) {
    var e11 = {};
    Object.keys(t2).forEach(function(i7) {
      if (S.includes(i7)) {
        var n6 = t2[i7];
        "string" == typeof n6 && n6 && (e11[i7.replace(/^liff\.ref\./, "")] = n6);
      }
    }), Object.keys(e11).length > 0 && (this.referrer = e11);
  }, p13.prototype.beforeInitFinished = function() {
    return __awaiter(this, void 0, void 0, function() {
      var t2, i7, n6, r10, o6, c13, p14, m13, I7, L7, v11, y10;
      return __generator(this, function(e11) {
        switch (e11.label) {
          case 0:
            if (t2 = L2.parse(window.location.search), this.prepareReferrer(t2), i7 = E3(), !(n6 = null == i7 ? void 0 : i7.utsTracking)) return [2];
            if (r10 = c4(), o6 = r10.liffId, c13 = r10.analytics, "auto" !== n6.mode || !c13) return [3, 6];
            i.warn("[LIFF Analytics] LIFF Analytics is deprecated and will be removed in a future version. Please migrate to alternative analytics solutions."), i.debug("[LIFFUTS] ".concat((/* @__PURE__ */ new Date()).toUTCString())), e11.label = 1;
          case 1:
            return e11.trys.push([1, 3, , 4]), p14 = this, [4, new Promise(function(t3, e12) {
              var i8 = window.uts, n7 = document.createElement("script");
              n7.type = "text/javascript", n7.src = "https://static.line-scdn.net/uts/edge/4.1.0/uts.js", n7.onload = function() {
                var e13 = window.uts;
                t3(e13), window.uts = i8;
              }, n7.onerror = function(t4) {
                e12(t4);
              }, document.getElementsByTagName("head")[0].appendChild(n7);
            })];
          case 2:
            return p14.uts = e11.sent(), [3, 4];
          case 3:
            return m13 = e11.sent(), i.debug("[LIFFUTS] cannot load UTS, reason: ".concat(m13)), [2];
          case 4:
            return I7 = __assign(__assign({}, c13.context), { utsId: c13.context.utsId, appName: c13.context.appName, appEnv: c13.context.appEnv || "release" }), L7 = __assign(__assign({ endpoint: "https://uts-front.line-apps.com" }, c13.options), { sampleRate: this.changeRatioToUTSFormat(n6.sendRatio), version: "current" }), this.uts.init(I7, L7), [4, b6()];
          case 5:
            (v11 = e11.sent()) && (i.debug("[LIFFUTS][mid] ".concat(v11)), this.uts.setMid(v11)), (null == i7 ? void 0 : i7.tid) && (i.debug("[LIFFUTS][tid] ".concat(i7.tid)), this.uts.setTid(i7.tid)), this.referrer && (i.debug("liff.ref.referrer", this.referrer), this.uts.setSessionParams(this.referrer)), o6 && this.setLiffId(o6), this.setIsLoggedIn(e3()), this.setVersion(r4()), y10 = j(location.href), i.debug("[LIFFUTS][url] ".concat(y10)), this.uts.setUrl(y10), this.liffCore.analytics = this.createDeprecatedUtsProxy(this.uts), this.injected = true, e11.label = 6;
          case 6:
            return [2];
        }
      });
    });
  }, p13.prototype.beforeInitSuccess = function() {
    return this.injected && (this.setIsLiffSuccessful(true), this.sendLiffInit()), Promise.resolve();
  }, p13.prototype.initError = function() {
    return this.injected && (this.setIsLiffSuccessful(false), this.sendLiffInit()), Promise.resolve();
  }, p13;
})(a);
var v7 = function(t2) {
  i.warn("[LIFF Analytics] LIFF Analytics is deprecated and will be removed in a future version. Please migrate to alternative analytics solutions. Called function: sendShareTargetPicker"), i.debug("[LIFFUTS][sendCustom] liff.shareTargetPicker"), t2.sendCustom({ type: "liffSdk", params: { placeId: "liff.shareTargetPicker" } });
};

// node_modules/@liff/scan-code-v2/lib/index.es.js
var s9;
var u10 = (function() {
  function o6(o7, t2) {
    var n6 = this;
    this.resolve = o7, this.reject = t2, this.onSubmit = function(o8) {
      var t3 = o8.message;
      n6.resolve({ value: t3 }), n6.destroy();
    }, this.onClose = function() {
      n6.resolve({ value: null }), n6.destroy();
    }, this.onCancel = function() {
      n6.resolve({ value: null }), n6.destroy();
    }, this.onError = function(o8) {
      n6.reject(o8), n6.destroy();
    }, this.start();
  }
  return o6.prototype.start = function() {
    Re.on("submit", this.onSubmit), Re.on("close", this.onClose), Re.on("cancel", this.onCancel), Re.on("error", this.onError);
  }, o6.prototype.destroy = function() {
    Re.off("submit", this.onSubmit), Re.off("close", this.onClose), Re.off("cancel", this.onCancel), Re.off("error", this.onError), s9 = void 0;
  }, o6;
})();
function f11() {
  return __awaiter(this, void 0, void 0, function() {
    return __generator(this, function(o6) {
      return k4.scanCodeV2(), s9 && s9.destroy(), [2, new Promise(function(o7, t2) {
        s9 = new u10(o7, t2), Re.open({ url: "https://liff.line.me/1656359117-jxmx5e11" }).catch(function(o8) {
          null == s9 || s9.destroy(), t2(o8);
        });
      })];
    });
  });
}
var l13 = (function(t2) {
  function n6() {
    return null !== t2 && t2.apply(this, arguments) || this;
  }
  return __extends(n6, t2), Object.defineProperty(n6.prototype, "name", { get: function() {
    return "scanCodeV2";
  }, enumerable: false, configurable: true }), n6.prototype.install = function() {
    return f11;
  }, n6;
})(a);
var c9 = new l13();

// node_modules/@liff/window-postmessage/lib/index.es.js
var n5 = {};
function i6() {
  return n5;
}
function s10(e11, r10) {
  var o6 = i6(), n6 = __read(r10.split("."), 1)[0], s12 = o6[r10];
  s12 && e11.removeEventListener(n6, s12), o6[r10] = null;
}
var f12 = false;
var a8 = false;
function c10(e11, r10, o6, i7) {
  f12 || (a8 = (function() {
    var t2 = false;
    try {
      var e12 = Object.defineProperty({}, "passive", { get: function() {
        return t2 = true, false;
      } });
      window.addEventListener("test", e12, e12), window.removeEventListener("test", e12, e12);
    } catch (r11) {
      t2 = false;
    }
    return t2;
  })(), f12 = true);
  var c12 = __read(r10.split("."), 1)[0];
  return new Promise(function(t2) {
    var f13 = function(n6) {
      t2(n6), o6 && o6(n6), i7 && i7.once && s10(e11, r10);
    };
    !(function(t3, e12) {
      n5[t3] = e12;
    })(r10, f13), e11.addEventListener(c12, f13, !!a8 && i7);
  });
}
function u11(t2, o6, n6, i7) {
  if (void 0 === n6 && (n6 = {}), "object" != typeof t2 || !t2.postMessage) throw b(E, "target must be window object");
  if ("string" != typeof o6) throw b(E, "keyname must be string");
  if ("object" != typeof n6) throw b(E, "incorrect body format. It should be Object or Array comprised of Object");
  if (!i7) throw b(E, "serverEndPointUrl isn't passed. please fill up with proper url");
  if ("*" === i7) throw new Error("serverEndPointUrl doesn't allow to set '*'");
  var s12 = { name: o6, body: n6 };
  t2.postMessage(s12, i7);
}
function m10(t2, e11, r10, n6) {
  c10(t2, "message.".concat(e11), /* @__PURE__ */ (function(t3, e12, r11) {
    return function(n7) {
      i.debug("messageReceive", n7), n7.origin === r11 && n7.data.name === t3 && e12(n7);
    };
  })(e11, r10, n6));
}

// node_modules/@liff/share-target-picker/lib/index.es.js
var R5 = (function() {
  function i7() {
    this.payloadToShareTargetPicker = null, this.popupWindow = null, this.doesWaitForSubwindowResult = false;
  }
  return i7.getInstance = function() {
    return i7.instance ? i7.instance.reset() : i7.instance = new i7(), i7.instance;
  }, i7.prototype.init = function(i8) {
    return __awaiter(this, void 0, void 0, function() {
      var t2, r10;
      return __generator(this, function(e11) {
        switch (e11.label) {
          case 0:
            return e11.trys.push([0, 5, , 6]), this.liffId = i8.referrer.liffId, this.doesWaitForSubwindowResult = !(!i8.options || !i8.options.waitForSubwindowResult), this.allowPostMessageOrigin = this.initAllowPostMessageOrigin(), this.payloadToShareTargetPicker = this.buildPayloadToShareTargetPicker(i8), window.AbortController && (this.abortController = new window.AbortController()), this.prepareAnotherWindow(), [4, this.initOtt()];
          case 1:
            return e11.sent(), this.initListener(), this.openAnotherWindow(), this.doesWaitForSubwindowResult ? [4, this.pollingShareResult()] : [3, 3];
          case 2:
            return t2 = e11.sent(), this.finalize(), [2, t2];
          case 3:
          case 6:
            return [2];
          case 4:
            return [3, 6];
          case 5:
            if (r10 = e11.sent(), this.finalize(), "AbortError" !== r10.name) throw r10;
            return [3, 6];
        }
      });
    });
  }, i7.prototype.resetAllVariables = function() {
    this.liffId = "", this.allowPostMessageOrigin = "", this.payloadToShareTargetPicker = null, this.ott = "", this.popupWindow = null, this.timeoutIDForHealthCheck = null, this.abortController = null, this.internalError = null, this.doesWaitForSubwindowResult = false;
  }, i7.prototype.reset = function() {
    this.finalize(), this.resetAllVariables();
  }, i7.prototype.finalize = function() {
    var t2, e11;
    this.abortController && this.abortController.abort(), u2() || (t2 = this.timeoutIDForHealthCheck, e11 = this.popupWindow, s10(window, "message.receivedHealthcheck"), t2 && clearTimeout(t2), e11 && !e11.closed && e11.close());
  }, i7.prototype.buildPayloadToShareTargetPicker = function(t2) {
    return { messages: t2.messages, isMultiple: t2.isMultiple, referrer: t2.referrer };
  }, i7.prototype.initAllowPostMessageOrigin = function(t2) {
    return void 0 === t2 && (t2 = l7("shareTargetPicker")), W(t2);
  }, i7.prototype.initOtt = function() {
    return __awaiter(this, void 0, void 0, function() {
      var t2, i8, r10;
      return __generator(this, function(e11) {
        switch (e11.label) {
          case 0:
            return this.abortController && (t2 = this.abortController.signal), i8 = "".concat(l7("shareTargetPickerOtt"), "/").concat(this.liffId, "/ott"), r10 = this, [4, f3(i8, { method: "GET", signal: t2 }).then(function(t3) {
              return t3.ott;
            })];
          case 1:
            return r10.ott = e11.sent(), [2];
        }
      });
    });
  }, i7.prototype.prepareAnotherWindow = function() {
    u2() || ("ios" !== e6() || J() ? this.popupWindow = window.open("", "liffpopup", "width=480, height=640, menubar=no, toolbar=no, scrollbars=yes") : this.popupWindow = window.open());
  }, i7.prototype.openAnotherWindow = function() {
    if (u2() && this.payloadToShareTargetPicker) t2 = this.liffId, e11 = this.ott, i8 = this.payloadToShareTargetPicker, r10 = { liffId: t2, ott: e11, data: JSON.stringify(i8), closeModals: false }, location.href = "".concat("line://picker", "?").concat(L2.stringify(r10));
    else {
      if (this.timeoutIDForHealthCheck = window.setTimeout(this.healthCheck.bind(this), 1e3), !this.popupWindow) throw b(l2);
      !(function(t3, e12, i9) {
        var r11 = { liffId: e12, ott: i9 };
        t3.location.href = "".concat(l7("shareTargetPicker"), "?").concat(L2.stringify(r11));
      })(this.popupWindow, this.liffId, this.ott);
    }
    var t2, e11, i8, r10;
  }, i7.prototype.initListener = function() {
    var t2, e11;
    u2() || (t2 = this.onReceivedHealthcheck.bind(this), e11 = this.allowPostMessageOrigin, m10(window, "receivedHealthcheck", t2, e11));
  }, i7.prototype.healthCheck = function() {
    return __awaiter(this, void 0, void 0, function() {
      var t2;
      return __generator(this, function(e11) {
        switch (e11.label) {
          case 0:
            if (this.popupWindow && !this.popupWindow.closed) return [3, 7];
            if (!this.doesWaitForSubwindowResult) return [3, 5];
            e11.label = 1;
          case 1:
            return e11.trys.push([1, 3, , 4]), [4, this.onCanceled()];
          case 2:
            return e11.sent(), [3, 4];
          case 3:
            return t2 = e11.sent(), this.internalError = t2, [3, 4];
          case 4:
            return [3, 6];
          case 5:
            this.finalize(), e11.label = 6;
          case 6:
            return [3, 8];
          case 7:
            i8 = this.popupWindow, r10 = this.allowPostMessageOrigin, u11(i8, "healthcheck", void 0, r10), this.timeoutIDForHealthCheck = window.setTimeout(this.healthCheck.bind(this), 1e3), e11.label = 8;
          case 8:
            return [2];
        }
        var i8, r10;
      });
    });
  }, i7.prototype.onReceivedHealthcheck = function() {
    if (!this.popupWindow || !this.payloadToShareTargetPicker) throw b(l2);
    var t2, e11, i8;
    t2 = this.popupWindow, e11 = this.payloadToShareTargetPicker, i8 = this.allowPostMessageOrigin, u11(t2, "ready", e11, i8);
  }, i7.prototype.onCanceled = function() {
    return __awaiter(this, void 0, void 0, function() {
      var t2, i8;
      return __generator(this, function(e11) {
        switch (e11.label) {
          case 0:
            if (u2() || !this.ott) throw new Error("need to call with ott in client");
            return this.abortController && (t2 = this.abortController.signal), i8 = { liffId: this.liffId, ott: this.ott }, [4, f3("".concat(l7("shareTargetPickerResult"), "?").concat(L2.stringify(i8)), { method: "POST", signal: t2, headers: { Accept: "application/json", "Content-Type": "application/x-www-form-urlencoded" }, body: "result=CANCEL" })];
          case 1:
            return [2, "ok" === e11.sent().status];
        }
      });
    });
  }, i7.prototype.getShareResult = function() {
    return __awaiter(this, void 0, void 0, function() {
      var t2, i8;
      return __generator(this, function(e11) {
        if (!this.ott) throw new Error("need to call with ott in client");
        return this.abortController && (t2 = this.abortController.signal), i8 = { liffId: this.liffId, ott: this.ott }, i.debug("fetch: getShareResult"), [2, f3("".concat(l7("shareTargetPickerResult"), "?").concat(L2.stringify(i8)), { method: "GET", headers: { Accept: "application/json" }, signal: t2 })];
      });
    });
  }, i7.isPollingTimeOut = function(t2, e11) {
    return (e11 - t2) / 6e4 >= 10;
  }, i7.prototype.pollingShareResult = function() {
    return __awaiter(this, void 0, void 0, function() {
      var t2, r10;
      return __generator(this, function(e11) {
        switch (e11.label) {
          case 0:
            t2 = Date.now(), e11.label = 1;
          case 1:
            if (i7.isPollingTimeOut(t2, Date.now())) return [3, 4];
            if (this.internalError) throw this.internalError;
            return [4, this.getShareResult()];
          case 2:
            if ((r10 = e11.sent()) && r10.result) switch (r10.result) {
              case "SUCCESS":
                return [2, { status: "success" }];
              case "CANCEL":
                return [2];
              default:
                throw new Error(r10.resultDescription);
            }
            return [4, new Promise(function(t3) {
              setTimeout(t3, 500);
            })];
          case 3:
            return e11.sent(), [3, 1];
          case 4:
            throw new Error("Timeout: not finished within ".concat(10, "min"));
        }
      });
    });
  }, i7;
})();
var O5 = (function(n6) {
  function c12() {
    var i7 = n6.apply(this, __spreadArray([], __read(arguments), false)) || this;
    return i7.shareTargetPicker = function(n7) {
      for (var c13 = [], u13 = 1; u13 < arguments.length; u13++) c13[u13 - 1] = arguments[u13];
      return __awaiter(i7, __spreadArray([n7], __read(c13), false), void 0, function(t2, i8) {
        var r10, o6, n8, c14, u14, f13, v11;
        return void 0 === i8 && (i8 = {}), __generator(this, function(e11) {
          switch (e11.label) {
            case 0:
              if (k4.shareTargetPicker(), !t2 || !Array.isArray(t2) || 0 === t2.length) throw b(E, "no proper argument");
              if (t2.length > m) throw b(E, "exceed the limit of num of messages");
              if (!(r10 = c4().liffId)) throw b(T);
              window.liff && (o6 = window.liff).analytics && v7(o6.analytics), n8 = void 0 === i8.isMultiple || i8.isMultiple, e11.label = 1;
            case 1:
              return e11.trys.push([1, 3, , 4]), c14 = R5.getInstance(), u14 = r5(), f13 = { waitForSubwindowResult: true }, u2() && u14 && p2(u14, "10.11.0") < 0 && (f13.waitForSubwindowResult = false), [4, c14.init({ messages: t2, isMultiple: n8, referrer: { liffId: r10, url: location.origin }, options: f13 })];
            case 2:
              return [2, e11.sent()];
            case 3:
              throw (v11 = e11.sent()) instanceof y ? v11 : b(o, v11.message);
            case 4:
              return [2];
          }
        });
      });
    }, i7;
  }
  return __extends(c12, n6), Object.defineProperty(c12.prototype, "name", { get: function() {
    return "shareTargetPicker";
  }, enumerable: false, configurable: true }), c12.prototype.install = function() {
    return this.shareTargetPicker;
  }, c12;
})(a);
var E6 = new O5();

// node_modules/@liff/create-shortcut-on-home-screen/lib/index.es.js
function S6(n6, e11) {
  return __awaiter(this, void 0, void 0, function() {
    var t2, i7;
    return __generator(this, function(r10) {
      switch (r10.label) {
        case 0:
          return t2 = l7("createShortcutOnHomeScreen"), (i7 = new URL(t2)).searchParams.append("liffId", n6), i7.searchParams.append("url", e11.url), e11.description && i7.searchParams.append("description", e11.description), [4, f3(i7.toString())];
        case 1:
          return [2, r10.sent().shortcutPageUrl];
      }
    });
  });
}
function g9(t2) {
  if (B(t2)) throw b(E, "LINE URL scheme are not supported in the current environment.");
}
function I6(n6, e11) {
  return __awaiter(this, void 0, void 0, function() {
    var t2;
    return __generator(this, function(r10) {
      switch (r10.label) {
        case 0:
          return u2() ? [2] : [4, new Promise(function(t3) {
            setTimeout(t3, 1e3);
          })];
        case 1:
          return r10.sent(), "hidden" === document.visibilityState ? [2] : (g9(e11.url), [4, S6(n6, e11)]);
        case 2:
          return t2 = r10.sent(), s8({ url: t2, external: true }), [2];
      }
    });
  });
}
function O6(n6, e11) {
  return __awaiter(this, void 0, void 0, function() {
    var t2, i7;
    return __generator(this, function(r10) {
      switch (r10.label) {
        case 0:
          return t2 = { liffId: n6, targetUrl: e11.url, description: e11.description }, i7 = "".concat("line://shortcut/liff", "?").concat(L2.stringify(t2)), location.href = i7, [4, I6(n6, e11)];
        case 1:
          return r10.sent(), [2];
      }
    });
  });
}
function P3(n6, e11) {
  return __awaiter(this, void 0, void 0, function() {
    var t2;
    return __generator(this, function(r10) {
      switch (r10.label) {
        case 0:
          return g9(e11.url), [4, S6(n6, e11)];
        case 1:
          return t2 = r10.sent(), s8({ url: t2, external: true }), [2];
      }
    });
  });
}
function H3(t2) {
  var r10;
  if (void 0 === t2.url || null === t2.url || "" === t2.url) throw b(E, "no proper argument");
  var n6 = E3();
  if (!(null === (r10 = null == n6 ? void 0 : n6.availability.addToHomeLineScheme) || void 0 === r10 ? void 0 : r10.permission)) {
    if (B(t2.url)) throw b(i3, "No permission to specify line schema in url.");
    if (t2.description) throw b(i3, "No permission to specify description.");
  }
  if (!B(t2.url)) {
    if (!n6) throw b(i3, "Could not get Context from server.");
    n6.liffId !== F2(t2.url) && b3(t2.url, n6.endpointUrl);
  }
}
function L6(n6) {
  return __awaiter(this, void 0, void 0, function() {
    return __generator(this, function(t2) {
      switch (t2.label) {
        case 0:
          return H3(n6), k4.internalCreateShortcutOnHomeScreen(), [4, x5(n6)];
        case 1:
          return t2.sent(), [2];
      }
    });
  });
}
function U6(n6) {
  return __awaiter(this, void 0, void 0, function() {
    return __generator(this, function(t2) {
      switch (t2.label) {
        case 0:
          return H3(n6), k4.createShortcutOnHomeScreen(), [4, x5(n6)];
        case 1:
          return t2.sent(), [2];
      }
    });
  });
}
function x5(n6) {
  return __awaiter(this, void 0, void 0, function() {
    var t2;
    return __generator(this, function(r10) {
      switch (r10.label) {
        case 0:
          if (!(t2 = c4().liffId)) throw b(I, "Invalid LIFF ID.");
          return "ios" === e6() ? [4, P3(t2, n6)] : [3, 2];
        case 1:
          return r10.sent(), [3, 4];
        case 2:
          return [4, O6(t2, n6)];
        case 3:
          r10.sent(), r10.label = 4;
        case 4:
          return [2];
      }
    });
  });
}
var C6 = (function(t2) {
  function r10() {
    return null !== t2 && t2.apply(this, arguments) || this;
  }
  return __extends(r10, t2), Object.defineProperty(r10.prototype, "name", { get: function() {
    return "createShortcutOnHomeScreen";
  }, enumerable: false, configurable: true }), r10.prototype.install = function() {
    return function(t3) {
      return U6(t3);
    };
  }, r10;
})(a);
var N4 = (function(t2) {
  function r10() {
    return null !== t2 && t2.apply(this, arguments) || this;
  }
  return __extends(r10, t2), Object.defineProperty(r10.prototype, "name", { get: function() {
    return "internalCreateShortcutOnHomeScreen";
  }, enumerable: false, configurable: true }), r10.prototype.install = function() {
    return function(t3) {
      return L6(t3);
    };
  }, r10;
})(a);

// node_modules/@liff/iap/lib/index.es.js
function l14(e11) {
  return __awaiter(this, arguments, void 0, function(t2) {
    var e12 = t2.productIds;
    return __generator(this, function(t3) {
      switch (t3.label) {
        case 0:
          return [4, w6("iap.getPlatformProducts", { productIds: e12 }).catch(function(t4) {
            if (t4.code && t4.description) throw b(t4.code, t4.description);
            throw b(e2, "Failed to get platform products", { cause: t4 });
          })];
        case 1:
          return [2, t3.sent().products];
      }
    });
  });
}
var h10 = function(e11) {
  return __awaiter(void 0, [e11], void 0, function(t2) {
    var e12 = t2.productId, o6 = t2.orderId;
    return __generator(this, function(t3) {
      switch (t3.label) {
        case 0:
          if (!window.confirm("Proceed with a test in-app purchase?")) throw b("CANCELED", "Transaction was canceled.");
          return [4, f3(l7("iapVirtualConfirm"), { method: "POST", body: JSON.stringify({ productId: e12, orderId: o6 }) })];
        case 1:
          return t3.sent(), [2];
      }
    });
  });
};
var m11 = function(e11) {
  return __awaiter(void 0, [e11], void 0, function(t2) {
    var e12, o6 = t2.productId, n6 = t2.orderId;
    return __generator(this, function(t3) {
      switch (t3.label) {
        case 0:
          return (null == (e12 = E3()) ? void 0 : e12.isIapSandbox) ? [4, h10({ productId: o6, orderId: n6 })] : [3, 2];
        case 1:
        case 3:
          return t3.sent(), [2];
        case 2:
          return [4, w6("iap.createPayment", { productId: o6, orderId: n6 }).catch(function(t4) {
            if (t4.code && t4.description) throw b(t4.code, t4.description);
            throw b(e2, "Failed to get platform products", { cause: t4 });
          })];
      }
    });
  });
};
var v8 = (function(i7) {
  function s12() {
    return null !== i7 && i7.apply(this, arguments) || this;
  }
  return __extends(s12, i7), Object.defineProperty(s12.prototype, "name", { get: function() {
    return "iap";
  }, enumerable: false, configurable: true }), s12.prototype.install = function() {
    var e11 = this;
    return { getPlatformProducts: function() {
      for (var i8 = [], u13 = 0; u13 < arguments.length; u13++) i8[u13] = arguments[u13];
      return __awaiter(e11, void 0, void 0, function() {
        return __generator(this, function(t2) {
          return k4.iap(), [2, l14.apply(void 0, __spreadArray([], __read(i8), false))];
        });
      });
    }, createPayment: function() {
      for (var i8 = [], u13 = 0; u13 < arguments.length; u13++) i8[u13] = arguments[u13];
      return __awaiter(e11, void 0, void 0, function() {
        return __generator(this, function(t2) {
          return k4.iap(), [2, m11.apply(void 0, __spreadArray([], __read(i8), false))];
        });
      });
    }, requestConsentAgreement: function() {
      return __awaiter(e11, void 0, void 0, function() {
        return __generator(this, function(e12) {
          return k4.iap(), [2, __awaiter(void 0, void 0, void 0, function() {
            return __generator(this, function(t2) {
              switch (t2.label) {
                case 0:
                  return [4, w6("iap.requestConsentAgreement").catch(function(t3) {
                    if (t3.code && t3.description) throw b(t3.code, t3.description);
                    throw b(e2, "Failed to request consent agreement", { cause: t3 });
                  })];
                case 1:
                  return t2.sent(), [2];
              }
            });
          })];
        });
      });
    } };
  }, s12;
})(a);

// node_modules/@liff/request-friendship/lib/index.es.js
var v9;
var w9 = Re.on;
var b7 = Re.off;
var R6 = Re.open;
var E7 = (function() {
  function t2(t3, r10) {
    var s12 = this;
    this.onSubmit = function(t4) {
      return __awaiter(s12, void 0, void 0, function() {
        return __generator(this, function(e11) {
          return t4.ADD_FRIEND_ERROR ? this.reject(b(o, t4.ADD_FRIEND_ERROR_MESSAGE || t4.ADD_FRIEND_ERROR)) : this.resolve(), this.teardown(), [2];
        });
      });
    }, this.onClose = function() {
      return __awaiter(s12, void 0, void 0, function() {
        return __generator(this, function(t4) {
          return this.resolve(), this.teardown(), [2];
        });
      });
    }, this.onCancel = function() {
      return __awaiter(s12, void 0, void 0, function() {
        return __generator(this, function(t4) {
          return this.reject(b(t, "user didn't complete the friend request")), this.teardown(), [2];
        });
      });
    }, this.onError = function(t4) {
      return __awaiter(s12, void 0, void 0, function() {
        return __generator(this, function(e11) {
          return this.reject(t4), this.teardown(), [2];
        });
      });
    }, this.resolve = t3, this.reject = r10, this.setup();
  }
  return t2.prototype.setup = function() {
    w9("submit", this.onSubmit), w9("close", this.onClose), w9("cancel", this.onCancel), w9("error", this.onError);
  }, t2.prototype.teardown = function() {
    b7("submit", this.onSubmit), b7("close", this.onClose), b7("cancel", this.onCancel), b7("error", this.onError), v9 = void 0;
  }, t2.prototype.open = function(t3) {
    var e11 = c4().liffId;
    e11 ? R6({ url: "".concat("https://liff.line.me/1656032314-CWSCEjzU"), appData: { liffId: e11, accessToken: x2() }, onBeforeTransition: t3 }).catch(this.reject) : this.reject(b(T, "liffId is required"));
  }, t2;
})();
function D5() {
  return __awaiter(this, void 0, void 0, function() {
    var t2, e11;
    return __generator(this, function(i7) {
      switch (i7.label) {
        case 0:
          t2 = c4().liffId, i7.label = 1;
        case 1:
          return i7.trys.push([1, 3, , 4]), [4, p6("".concat(l7("oaAddFriendRateLimit"), "?liffId=").concat(t2), { method: "POST" })];
        case 2:
          return e11 = i7.sent(), [3, 4];
        case 3:
          throw i7.sent(), b(e2, "Failed to check rate limit");
        case 4:
          if (429 === e11.status) throw b(_, "Rate limit exceeded for friend request");
          if (!e11.ok) throw b(e2, "Failed to check rate limit");
          return [2];
      }
    });
  });
}
function j3() {
  return __awaiter(this, void 0, void 0, function() {
    return __generator(this, function(t2) {
      switch (t2.label) {
        case 0:
          return k4.requestFriendship(), v9 && v9.teardown(), [4, new Promise(function(t3, e11) {
            (v9 = new E7(t3, e11)).open(D5);
          })];
        case 1:
          return t2.sent(), [2];
      }
    });
  });
}
var y8 = (function(e11) {
  function i7() {
    return null !== e11 && e11.apply(this, arguments) || this;
  }
  return __extends(i7, e11), Object.defineProperty(i7.prototype, "name", { get: function() {
    return "requestFriendship";
  }, enumerable: false, configurable: true }), i7.prototype.install = function() {
    return j3;
  }, i7;
})(a);
var C7 = new y8();

// node_modules/@liff/activity/lib/index.es.js
var u12 = new I2();
var c11 = "activityCallState";
var v10 = "activityRecordingState";
var d11 = function(t2) {
  u12.setItem(c11, JSON.stringify(t2));
};
var m12 = function() {
  var t2 = u12.getItem(c11);
  return null === t2 ? null : JSON.parse(t2);
};
var s11 = function(t2) {
  u12.setItem(v10, JSON.stringify(t2));
};
var p12 = function() {
  var t2 = u12.getItem(v10);
  return null === t2 ? null : JSON.parse(t2);
};
function g10() {
  k4.activityGetCallState();
  var t2 = m12();
  if (null === t2) throw b(N, "Call state has not been received from the native client yet");
  return t2;
}
function y9() {
  k4.activityGetRecordingState();
  var t2 = p12();
  if (null === t2) throw b(N, "Recording state has not been received from the native client yet");
  return t2;
}
var S7 = (function(e11) {
  function n6() {
    return null !== e11 && e11.apply(this, arguments) || this;
  }
  return __extends(n6, e11), Object.defineProperty(n6.prototype, "name", { get: function() {
    return "activity";
  }, enumerable: false, configurable: true }), n6.prototype.install = function() {
    return !z() && u2() && (s6("activityCallStateChange", function(t2) {
      var e12;
      (null === (e12 = null == t2 ? void 0 : t2.detail) || void 0 === e12 ? void 0 : e12.data) && d11(t2.detail.data);
    }), s6("activityRecordingStateChange", function(t2) {
      var e12;
      (null === (e12 = null == t2 ? void 0 : t2.detail) || void 0 === e12 ? void 0 : e12.data) && s11(t2.detail.data);
    })), { getCallState: g10, getRecordingState: y9 };
  }, n6;
})(a);
var h11 = new S7();

// node_modules/@line/liff/index.mjs
var liffInstance = {};
var liff$1 = Object.defineProperties(liffInstance, {
  getOS: {
    value: e6,
    enumerable: true,
    writable: true
  },
  getVersion: {
    value: r4,
    enumerable: true,
    writable: true
  },
  getLanguage: {
    value: r9,
    enumerable: true,
    writable: true
  },
  getAppLanguage: {
    value: f8,
    enumerable: true,
    writable: true
  },
  getOrigins: {
    value: e9,
    enumerable: true,
    writable: true
  },
  isInClient: {
    value: u2,
    enumerable: true,
    writable: true
  },
  isLoggedIn: {
    value: e3,
    enumerable: true,
    writable: true
  },
  logout: {
    value: o4,
    enumerable: true,
    writable: true
  },
  getAccessToken: {
    value: x2,
    enumerable: true,
    writable: true
  },
  getIDToken: {
    value: X,
    enumerable: true,
    writable: true
  },
  getDecodedIDToken: {
    value: Z,
    enumerable: true,
    writable: true
  },
  getContext: {
    value: E3,
    enumerable: true,
    writable: true
  },
  openWindow: {
    value: s8,
    enumerable: true,
    writable: true
  },
  closeWindow: {
    value: r8,
    enumerable: true,
    writable: true
  },
  getFriendship: {
    value: N3(o5, "profile"),
    enumerable: true,
    writable: true
  },
  getAId: {
    value: y2,
    enumerable: true,
    writable: true
  },
  getProfilePlus: {
    value: S3,
    enumerable: true,
    writable: true
  },
  getIsVideoAutoPlay: {
    value: _3,
    enumerable: true,
    writable: true
  },
  getLineVersion: {
    value: r5,
    enumerable: true,
    writable: true
  },
  isApiAvailable: {
    value: T4,
    enumerable: true,
    writable: true
  },
  getProfile: {
    value: N3(n4, "profile"),
    enumerable: true,
    writable: true
  },
  sendMessages: {
    value: N3(l12, "chat_message.write"),
    enumerable: true,
    writable: true
  },
  subWindow: {
    value: Re,
    enumerable: true,
    writable: true
  },
  ready: {
    value: n2,
    enumerable: true,
    writable: true
  },
  id: {
    get: function() {
      return c4().liffId || null;
    },
    enumerable: true
  },
  _dispatchEvent: {
    value: v4,
    enumerable: true,
    writable: true
  },
  _call: {
    value: w6,
    enumerable: true,
    writable: true
  },
  _addListener: {
    value: s6,
    enumerable: true,
    writable: true
  },
  _removeListener: {
    value: u6,
    enumerable: true,
    writable: true
  },
  _postMessage: {
    value: p7,
    enumerable: true,
    writable: true
  }
});
var driver = new u();
var contextHolder = new s(driver, liff$1);
var use = new c(driver, contextHolder).install();
function applyModule(module) {
  use.call(liff$1, module);
}
[
  new c(driver, contextHolder),
  new w8(),
  new it(),
  new L5(),
  c9,
  L4,
  m4,
  U5,
  E6,
  b5,
  new p5(),
  new C6(),
  new N4(),
  new v8(),
  C7,
  h11
].forEach(applyModule);
var liff = liff$1;

// static/src/liff.ts
var INVITATION_STORAGE_KEY = "liff-invitation-credential";
function csrfToken() {
  const token = document.cookie.split("; ").find((cookie) => cookie.startsWith("csrftoken="))?.split("=")[1];
  return token ? decodeURIComponent(token) : void 0;
}
function cleanRedirectUri() {
  const url = new URL(window.location.href);
  url.search = "";
  url.hash = "";
  return url.toString();
}
function captureInvitationCredential() {
  const credential = new URLSearchParams(window.location.hash.slice(1)).get("invite");
  if (credential) {
    sessionStorage.setItem(INVITATION_STORAGE_KEY, credential);
    history.replaceState(null, "", cleanRedirectUri());
  }
  return credential;
}
function invitationHeaders() {
  return {
    "Content-Type": "application/json",
    "X-CSRFToken": csrfToken() ?? ""
  };
}
function isTerminalInvitationFailure(response) {
  return response.status === 410;
}
async function bootstrap({
  liffClient = liff,
  fetcher = fetch,
  navigate = (url) => window.location.assign(url)
} = {}) {
  const credential = captureInvitationCredential() ?? sessionStorage.getItem(INVITATION_STORAGE_KEY);
  const liffId = document.body.dataset.liffId;
  if (!liffId) {
    return;
  }
  await liffClient.init({ liffId });
  if (!liffClient.isLoggedIn()) {
    if (credential) {
      sessionStorage.setItem(INVITATION_STORAGE_KEY, credential);
    }
    liffClient.login({ redirectUri: cleanRedirectUri() });
    return;
  }
  const idToken = liffClient.getIDToken();
  if (!idToken) {
    throw new Error("LINE did not provide an ID token.");
  }
  const sessionResponse = await fetcher("/api/auth/line", {
    method: "POST",
    credentials: "same-origin",
    headers: invitationHeaders(),
    body: JSON.stringify({ id_token: idToken })
  });
  if (!sessionResponse.ok) {
    throw new Error("LINE session authentication failed.");
  }
  document.dispatchEvent(new CustomEvent("line-authenticated"));
  if (credential) {
    const acceptanceResponse = await fetcher("/api/leases/invitations/accept", {
      method: "POST",
      credentials: "same-origin",
      headers: invitationHeaders(),
      body: JSON.stringify({ credential })
    });
    if (acceptanceResponse.ok || isTerminalInvitationFailure(acceptanceResponse)) {
      sessionStorage.removeItem(INVITATION_STORAGE_KEY);
    } else {
      throw new Error("Invitation acceptance is temporarily unavailable.");
    }
  }
  navigate("/app");
}
void bootstrap();
export {
  INVITATION_STORAGE_KEY,
  bootstrap,
  captureInvitationCredential,
  cleanRedirectUri
};
