/* Cortex brain shell — a shaded WebGL surface behind the memory field.
   Mesh: Grab3D "Human Brain" (CC0 1.0), decimated to a compact local asset.
   The shell is translucent so memories remain visible inside it. */

(function () {
  "use strict";

  const VERT = `
    attribute vec3 aPosition;
    attribute vec3 aNormal;
    uniform float uYaw;
    uniform float uPitch;
    uniform vec2 uResolution;
    uniform float uScale;
    uniform vec2 uPan;
    varying vec3 vNormal;
    varying float vDepth;

    void main() {
      float cy = cos(uYaw);
      float sy = sin(uYaw);
      float cp = cos(uPitch);
      float sp = sin(uPitch);
      vec3 p = aPosition * 0.5;
      float x1 = p.x * cy + p.z * sy;
      float z1 = -p.x * sy + p.z * cy;
      float y1 = p.y * cp - z1 * sp;
      float z2 = p.y * sp + z1 * cp;
      float persp = 3.4 / (3.4 + z2 * 0.9);
      float base = min(uResolution.x, uResolution.y) * 0.92 * uScale;
      float sx = uResolution.x * 0.5 + x1 * base * persp + uPan.x;
      float sy2 = uResolution.y * 0.5 - y1 * base * persp + uPan.y;

      float nx1 = aNormal.x * cy + aNormal.z * sy;
      float nz1 = -aNormal.x * sy + aNormal.z * cy;
      float ny1 = aNormal.y * cp - nz1 * sp;
      float nz2 = aNormal.y * sp + nz1 * cp;
      vNormal = normalize(vec3(nx1, ny1, nz2));
      vDepth = z2;

      gl_Position = vec4(
        (sx / uResolution.x) * 2.0 - 1.0,
        1.0 - (sy2 / uResolution.y) * 2.0,
        clamp(z2 * 0.5, -1.0, 1.0),
        1.0
      );
    }
  `;

  const FRAG = `
    precision mediump float;
    varying vec3 vNormal;
    varying float vDepth;
    uniform float uAlpha;
    uniform vec3 uColor;

    void main() {
      vec3 n = normalize(vNormal);
      vec3 light = normalize(vec3(-0.25, 0.35, 0.90));
      float diffuse = max(dot(n, light), 0.0);
      float rim = pow(1.0 - abs(n.z), 2.2);
      float shade = 0.20 + diffuse * 0.52 + rim * 0.28;
      vec3 color = uColor * shade;
      color += vec3(0.04, 0.03, 0.10) * rim;
      gl_FragColor = vec4(color, uAlpha * (0.50 + diffuse * 0.42 + rim * 0.18));
    }
  `;

  function decode(base64) {
    const binary = atob(base64);
    const bytes = new Uint8Array(binary.length);
    for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
    return bytes;
  }

  function compile(gl, type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
      throw new Error(gl.getShaderInfoLog(shader) || "shader compile failed");
    }
    return shader;
  }

  const shell = {
    ready: false,
    failed: false,
    gl: null,
    program: null,
    buffers: null,
    count: 0,
    canvas: null,
    uniforms: {},
    opacity: 1,
  };

  function init(canvas) {
    const surface = typeof BRAIN_SURFACE !== "undefined" ? BRAIN_SURFACE : null;
    if (!canvas || !surface) return false;
    shell.canvas = canvas;
    const gl = canvas.getContext("webgl", {
      alpha: true,
      antialias: true,
      premultipliedAlpha: false,
      powerPreference: "high-performance",
    });
    if (!gl) { shell.failed = true; return false; }
    try {
      const program = gl.createProgram();
      gl.attachShader(program, compile(gl, gl.VERTEX_SHADER, VERT));
      gl.attachShader(program, compile(gl, gl.FRAGMENT_SHADER, FRAG));
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
        throw new Error(gl.getProgramInfoLog(program) || "program link failed");
      }
      gl.useProgram(program);

      const positionBytes = decode(surface.positions);
      const normalBytes = decode(surface.normals);
      const indexBytes = decode(surface.indices);
      const positions = new Int16Array(positionBytes.buffer, positionBytes.byteOffset, positionBytes.byteLength / 2);
      const normals = new Int8Array(normalBytes.buffer, normalBytes.byteOffset, normalBytes.byteLength);
      const indices = new Uint16Array(indexBytes.buffer, indexBytes.byteOffset, indexBytes.byteLength / 2);

      const posBuffer = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, posBuffer);
      gl.bufferData(gl.ARRAY_BUFFER, positions, gl.STATIC_DRAW);
      const normalBuffer = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, normalBuffer);
      gl.bufferData(gl.ARRAY_BUFFER, normals, gl.STATIC_DRAW);
      const indexBuffer = gl.createBuffer();
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, indexBuffer);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);

      const aPosition = gl.getAttribLocation(program, "aPosition");
      const aNormal = gl.getAttribLocation(program, "aNormal");
      gl.bindBuffer(gl.ARRAY_BUFFER, posBuffer);
      gl.enableVertexAttribArray(aPosition);
      gl.vertexAttribPointer(aPosition, 3, gl.SHORT, true, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, normalBuffer);
      gl.enableVertexAttribArray(aNormal);
      gl.vertexAttribPointer(aNormal, 3, gl.BYTE, true, 0, 0);

      shell.uniforms = {
        yaw: gl.getUniformLocation(program, "uYaw"),
        pitch: gl.getUniformLocation(program, "uPitch"),
        resolution: gl.getUniformLocation(program, "uResolution"),
        scale: gl.getUniformLocation(program, "uScale"),
        pan: gl.getUniformLocation(program, "uPan"),
        alpha: gl.getUniformLocation(program, "uAlpha"),
        color: gl.getUniformLocation(program, "uColor"),
      };
      shell.program = program;
      shell.gl = gl;
      shell.count = indices.length;
      shell.ready = true;
      return true;
    } catch (error) {
      shell.failed = true;
      shell.error = String(error);
      return false;
    }
  }

  function resize(gl, canvas, width, height) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const pixelW = Math.max(1, Math.round(width * dpr));
    const pixelH = Math.max(1, Math.round(height * dpr));
    if (canvas.width !== pixelW || canvas.height !== pixelH) {
      canvas.width = pixelW;
      canvas.height = pixelH;
    }
    gl.viewport(0, 0, pixelW, pixelH);
  }

  function draw(view) {
    if (!shell.ready || !shell.gl) return;
    const gl = shell.gl;
    const canvas = shell.canvas;
    if (!canvas || !view.width || !view.height) return;
    resize(gl, canvas, view.width, view.height);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.depthMask(false);
    gl.useProgram(shell.program);

    gl.uniform1f(shell.uniforms.yaw, view.yaw);
    gl.uniform1f(shell.uniforms.pitch, view.pitch);
    gl.uniform2f(shell.uniforms.resolution, view.width, view.height);
    gl.uniform1f(shell.uniforms.scale, view.scale);
    gl.uniform2f(shell.uniforms.pan, view.panX, view.panY);

    // back faces first, then front faces, for a soft volumetric read
    gl.enable(gl.CULL_FACE);
    gl.cullFace(gl.FRONT);
    gl.uniform1f(shell.uniforms.alpha, 0.16 * shell.opacity);
    gl.uniform3f(shell.uniforms.color, 0.26, 0.24, 0.44);
    gl.drawElements(gl.TRIANGLES, shell.count, gl.UNSIGNED_SHORT, 0);

    gl.cullFace(gl.BACK);
    gl.uniform1f(shell.uniforms.alpha, 0.78 * shell.opacity);
    gl.uniform3f(shell.uniforms.color, 0.40, 0.37, 0.64);
    gl.drawElements(gl.TRIANGLES, shell.count, gl.UNSIGNED_SHORT, 0);
  }

  window.CortexShell = { init: init, draw: draw, state: shell };
})();
