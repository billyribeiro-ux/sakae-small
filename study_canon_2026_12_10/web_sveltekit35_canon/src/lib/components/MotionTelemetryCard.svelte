<script lang="ts">
  import Icon from '@iconify/svelte';
  import { Pulse } from 'phosphor-svelte';
  import { Switch } from 'bits-ui';
  import Lenis from 'lenis';
  import { Renderer, Program, Mesh, Triangle } from 'ogl';
  import * as THREE from 'three';

  let { title, active = $bindable(true) }: { title: string; active?: boolean } = $props();
  let canvasHost = $state<HTMLCanvasElement | null>(null);
  let glHost = $state<HTMLCanvasElement | null>(null);

  $effect(() => {
    const lenis = new Lenis({ autoRaf: true });
    return () => {
      lenis.destroy();
    };
  });

  $effect(() => {
    if (!canvasHost) return;
    const renderer = new THREE.WebGLRenderer({ canvas: canvasHost, alpha: true, antialias: true });
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, 16 / 9, 0.1, 100);
    camera.position.z = 3;
    const geometry = new THREE.OctahedronGeometry(0.8);
    const material = new THREE.MeshBasicMaterial({ color: 0x60a5fa, wireframe: true });
    const mesh = new THREE.Mesh(geometry, material);
    scene.add(mesh);
    renderer.setSize(320, 180, false);
    renderer.render(scene, camera);
    return () => {
      geometry.dispose();
      material.dispose();
      renderer.dispose();
    };
  });

  $effect(() => {
    if (!glHost) return;
    const renderer = new Renderer({ canvas: glHost, alpha: true, dpr: 1 });
    const gl = renderer.gl;
    const geometry = new Triangle(gl);
    const program = new Program(gl, {
      vertex: 'attribute vec2 uv; attribute vec2 position; varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position, 0, 1); }',
      fragment: 'precision highp float; varying vec2 vUv; void main() { gl_FragColor = vec4(vUv.x * 0.2, 0.45, 0.85, 0.35); }',
    });
    const mesh = new Mesh(gl, { geometry, program });
    renderer.setSize(320, 90);
    renderer.render({ scene: mesh });
    return () => {
      gl.getExtension('WEBGL_lose_context')?.loseContext();
    };
  });
</script>

<article class="motion-card">
  <header class="card-head">
    <span class="icon-wrap">
      <Pulse size={18} weight="bold" />
      <Icon icon="ph:activity-bold" width={16} height={16} />
    </span>
    <h3>{title}</h3>
    <Switch.Root bind:checked={active} class="toggle-root" aria-label="Toggle live stream">
      <Switch.Thumb class="toggle-thumb" />
    </Switch.Root>
  </header>
  <canvas bind:this={canvasHost} class="preview-canvas" width="320" height="180"></canvas>
  <canvas bind:this={glHost} class="shader-strip" width="320" height="90"></canvas>
</article>

<style>
  .motion-card {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border-radius: 0.75rem;
    border: 1px solid oklch(0.32 0.03 255);
    background: oklch(0.18 0.02 255);
  }

  .card-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
  }

  .icon-wrap {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    color: oklch(0.72 0.14 245);
  }

  h3 {
    margin: 0;
    font-size: 1rem;
    flex: 1;
  }

  .preview-canvas,
  .shader-strip {
    width: 100%;
    height: auto;
    border-radius: 0.5rem;
    background: oklch(0.12 0.02 255);
  }
</style>
