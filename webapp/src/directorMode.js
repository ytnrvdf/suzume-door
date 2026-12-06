import * as THREE from "three";

function easeInOutSine(t) {
  const c = THREE.MathUtils.clamp(t, 0, 1);
  return -(Math.cos(Math.PI * c) - 1) / 2;
}

function easeOutCubic(t) {
  const c = THREE.MathUtils.clamp(t, 0, 1);
  return 1 - Math.pow(1 - c, 3);
}

function smoothSeg(time, start, end) {
  return easeInOutSine((time - start) / Math.max(1e-4, end - start));
}

function lerpAngle(a, b, t) {
  let diff = ((b - a + Math.PI) % (Math.PI * 2)) - Math.PI;
  if (diff < -Math.PI) diff += Math.PI * 2;
  return a + diff * t;
}

/**
 * Gentle, Graceful Makoto Shinkai DirectorMode (40.5s cinematic sequence — '0' to play, '9' to record):
 *  1. (0.0  - 9.2s)  Very slow, serene look around the quiet flooded rotunda (left -> sky/right -> rest on door)
 *  2. (9.2  - 15.2s) Calm, gentle walk across the shallow water toward the freestanding white door
 *  3. (15.2 - 21.4s) Gentle brass knob twist -> slow hesitant crack (0->20%) -> smooth normal-speed open (20->90%)
 *  4. (21.4 - 23.8s) Quiet gaze up at the sparkling stars & down at the violet threshold wildflowers
 *  5. (23.8 - 26.6s) Graceful step straight through the open doorway (triggers clean jelly transition)
 *  6. (26.6 - 29.8s) Smooth 180° turn around to look back at the open door & opposite Ever-After world
 *  7. (29.8 - 37.2s) Slowly circling to the viewer's RIGHT (around the -X brick & ivy side!) inspecting the
 *                    door edge-on — glancing slowly down at bricks/water & slowly up along the tall frame —
 *                    curving smoothly around to the front near the door
 *  8. (37.2 - 40.5s) Serene final settle & 2s extra hold near the front of the open door gazing into the Ever-After
 */
export class DirectorMode {
  constructor(camera, playerController, doorController, waterSystem, audioManager) {
    this.camera = camera;
    this.player = playerController;
    this.door = doorController;
    this.water = waterSystem;
    this.audio = audioManager;

    this.active = false;
    this.time = 0;
    this.duration = 40.5;
    this.silentMode = false;

    this._euler = new THREE.Euler(0, 0, 0, "YXZ");
    this._lastStepIdx = -1;
    this._knobPlayed = false;
    this._creakStarted = false;
    this._creakStopped = false;
    this._lastRippleT = -1;
  }

  start({ silent = false } = {}) {
    this.active = true;
    this.time = 0;
    this.silentMode = silent;
    this._lastStepIdx = -1;
    this._knobPlayed = false;
    this._creakStarted = false;
    this._creakStopped = false;
    this._lastRippleT = -1;

    this.door.openFraction = 0.0;
    this.door.knobTwist = 0.0;
    this.door.holdOpenKey = false;
    this.door.holdCloseKey = false;
    this.door.isMoving = false;
    if (this.door.hingePivot) {
      this.door.hingePivot.rotation.y = this.door.baseHingeRotY;
    }
    if (this.door.handlePivot) {
      this.door.handlePivot.rotation.z = this.door.baseKnobRotZ;
    }

    this.applyPoseAt(0, true);
  }

  stop() {
    if (!this.active) return;
    this.active = false;
    if (!this.silentMode && this.audio) {
      this.audio.stopDoorMotion();
    }
    if (this.player) {
      this.player.pos.set(this.camera.position.x, 0, this.camera.position.z);
      this.player._euler.setFromQuaternion(this.camera.quaternion, "YXZ");
      this.player.yaw = this.player._euler.y;
      this.player.pitch = this.player._euler.x;
      this.player.velocity.set(0, 0, 0);
    }
  }

  update(dt) {
    if (!this.active) return { active: false, finished: false, doorIsMoving: false };

    this.time += dt;
    const finished = this.time >= this.duration;
    const t = Math.min(this.time, this.duration);
    const doorIsMoving = this.applyPoseAt(t, false);

    if (finished) {
      this.stop();
      return { active: false, finished: true, doorIsMoving: false };
    }
    return { active: true, finished: false, doorIsMoving };
  }

  applyPoseAt(t, isInitial) {
    // --- 1. Graceful Camera XZ Path ---
    let x = 0.0;
    let z = 6.25;
    let walking = false;
    let cadence = 4.0;

    // Back stop coordinates (slightly right of center so circling right around -X feels effortless)
    const backX = 0.20;
    const backZ = -2.65;
    const startCircleAng = Math.atan2(backZ, backX); // ~ -85.7 deg
    // Sweep CLOCKWISE toward viewer's RIGHT (around -X side = -180 deg) to front-left near door (-258 deg = +102 deg)
    const endCircleAng = THREE.MathUtils.degToRad(-258.0);

    if (t < 9.2) {
      x = 0.0;
      z = 6.25;
    } else if (t < 15.2) {
      // Calm, slow stroll across the flooded courtyard toward the door
      const u = smoothSeg(t, 9.2, 15.2);
      x = Math.sin(u * Math.PI) * -0.06;
      z = THREE.MathUtils.lerp(6.25, 1.24, u);
      walking = u > 0.04 && u < 0.96;
      cadence = 3.9;
    } else if (t < 21.4) {
      // Stand gently before the door as it cracks slowly open then glides open at normal speed
      const u = smoothSeg(t, 15.2, 21.4);
      x = THREE.MathUtils.lerp(0.0, -0.03, u);
      z = THREE.MathUtils.lerp(1.24, 1.08, u);
    } else if (t < 23.8) {
      // Lean gently forward gazing up at the Ever-After stars & threshold flowers
      const u = smoothSeg(t, 21.4, 23.8);
      x = THREE.MathUtils.lerp(-0.03, 0.0, u);
      z = THREE.MathUtils.lerp(1.08, 0.76, u);
    } else if (t < 26.6) {
      // Graceful step straight through the open doorway (crosses PORTAL_Z = 0.036 around t ≈ 24.65s)
      const u = smoothSeg(t, 23.8, 26.6);
      x = THREE.MathUtils.lerp(0.0, 0.14, u);
      z = THREE.MathUtils.lerp(0.76, -2.42, u);
      walking = u > 0.05 && u < 0.94;
      cadence = 4.4;
    } else if (t < 29.8) {
      // Settle smoothly on the far side while turning 180° around to look back at the door
      const u = easeOutCubic((t - 26.6) / 2.8);
      x = THREE.MathUtils.lerp(0.14, backX, u);
      z = THREE.MathUtils.lerp(-2.42, backZ, u);
    } else if (t < 37.2) {
      // Slowly circle to the viewer's RIGHT (around the -X brick & climbing ivy side!) back to the front near the door
      const u = smoothSeg(t, 29.8, 37.2);
      const ang = THREE.MathUtils.lerp(startCircleAng, endCircleAng, u);
      // Generous 2.82m arc clears the left brick L-corner (-1.24m) cleanly by > 1.5m
      const rad = THREE.MathUtils.lerp(2.66, 2.46, u) + Math.sin(u * Math.PI) * 0.24;
      x = Math.cos(ang) * rad;
      z = Math.sin(ang) * rad;
      walking = u > 0.04 && u < 0.96;
      cadence = 3.7;
    } else {
      // Serene final settle near the front of the open door
      const u = easeOutCubic((t - 37.2) / 1.3);
      const sx = Math.cos(endCircleAng) * 2.46;
      const sz = Math.sin(endCircleAng) * 2.46;
      x = THREE.MathUtils.lerp(sx, -0.42, u);
      z = THREE.MathUtils.lerp(sz, 2.34, u);
    }

    // --- 2. Whisper-Gentle Walking Head-Bob & Calm Expanding Water Ripples ---
    let bobY = 0;
    let bobX = 0;
    if (walking) {
      const phase = t * cadence;
      bobY = Math.sin(phase * 2.0) * 0.016;
      bobX = Math.cos(phase) * 0.0055;

      const stepIdx = Math.floor((phase + Math.PI * 0.5) / Math.PI);
      if (!isInitial && stepIdx > this._lastStepIdx) {
        this._lastStepIdx = stepIdx;
        if (this.water) {
          const side = stepIdx % 2 === 0 ? 0.16 : -0.16;
          this.water.spawnRipple(x + side, z, 0.70);
        }
        if (!this.silentMode && this.audio) {
          this.audio.playFootstep("water", 0.60);
        }
      }
    } else {
      bobY = Math.sin(t * 1.1) * 0.004;
    }

    const eyeY = 1.56 + bobY;

    // --- 3. Slow, Serene Camera Yaw & Pitch Choreography ---
    let yaw = 0.0;
    let pitch = -0.02;

    if (t < 1.0) {
      yaw = 0.0;
      pitch = -0.02;
    } else if (t < 4.0) {
      // Very slow, calm pan left & gently upward taking in the shaded Left Wing & rusted dome
      const u = smoothSeg(t, 1.0, 4.0);
      yaw = THREE.MathUtils.lerp(0.0, 0.46, u); // +26° left
      pitch = THREE.MathUtils.lerp(-0.02, 0.11, u);
    } else if (t < 7.4) {
      // Slow graceful sweep across the cobalt sky & dome over to the sunlit Right Wing
      const u = smoothSeg(t, 4.0, 7.4);
      yaw = THREE.MathUtils.lerp(0.46, -0.44, u); // -25° right
      pitch = 0.11 - Math.sin(u * Math.PI) * 0.03 - u * 0.03;
    } else if (t < 9.2) {
      // Gently bring gaze back to rest on the freestanding white door
      const u = smoothSeg(t, 7.4, 9.2);
      yaw = THREE.MathUtils.lerp(-0.44, 0.0, u);
      pitch = THREE.MathUtils.lerp(0.08, -0.025, u);
    } else if (t < 15.2) {
      // Calm walk forward, softly lowering gaze toward the brass doorknob as we arrive
      const u = smoothSeg(t, 9.2, 15.2);
      yaw = THREE.MathUtils.lerp(0.0, 0.075, u);
      pitch = THREE.MathUtils.lerp(-0.025, -0.105, u);
    } else if (t < 18.6) {
      // Watch the brass knob turn & the door slowly crack open
      const u = smoothSeg(t, 15.2, 18.6);
      yaw = THREE.MathUtils.lerp(0.075, 0.02, u);
      pitch = THREE.MathUtils.lerp(-0.105, -0.04, u);
    } else if (t < 21.4) {
      // Calmly lift gaze as the door opens smoothly into the Ever-After meadow
      const u = smoothSeg(t, 18.6, 21.4);
      yaw = THREE.MathUtils.lerp(0.02, 0.0, u);
      pitch = THREE.MathUtils.lerp(-0.04, 0.05, u);
    } else if (t < 23.8) {
      // Quiet wonder gazing up toward the ~50° sparkling stars, then down to the threshold flowers
      const u = (t - 21.4) / 2.4;
      const gazeArc = Math.sin(u * Math.PI);
      yaw = Math.sin(u * Math.PI) * -0.04;
      pitch = 0.05 + gazeArc * 0.22 - easeInOutSine(u) * 0.09;
    } else if (t < 26.6) {
      // Steady forward gaze stepping cleanly through the open doorway
      const u = smoothSeg(t, 23.8, 26.6);
      yaw = THREE.MathUtils.lerp(0.0, -0.04, u);
      pitch = THREE.MathUtils.lerp(-0.04, -0.03, u);
    } else if (t < 29.2) {
      // Unhurried 180° turn around to look back at the open door
      const u = smoothSeg(t, 26.6, 29.2);
      // From (backX=+0.20, backZ=-2.65) looking at (0,0): dx=-0.20, dz=+2.65 -> yaw = atan2(-dx, -dz) = atan2(+0.20, -2.65)
      const backLookYaw = Math.atan2(backX, backZ);
      yaw = lerpAngle(-0.04, backLookYaw, u);
      pitch = THREE.MathUtils.lerp(-0.03, -0.08, u);
    } else if (t < 29.8) {
      // Brief pause of curiosity before circling right around the door
      yaw = Math.atan2(backX, backZ);
      pitch = -0.08;
    } else {
      // Slowly circling right (around -X brick & ivy side) inspecting the door bottom -> top -> front!
      const dx = 0.0 - x;
      const dz = 0.0 - z;
      const horizDist = Math.max(0.1, Math.hypot(dx, dz));
      const doorYaw = Math.atan2(-dx, -dz);

      // Slow curious vertical inspection while walking around the side:
      //  29.8 - 32.4s: slowly look down at the red brick L-corner, sill & water reflection (1.34 -> 0.42)
      //  32.4 - 35.4s: slowly look upward along the tall white frame & ivy against blue sky (0.42 -> 2.26)
      //  35.4 - 37.8s: gently settle back to eye level near the front gazing into the Ever-After (2.26 -> 1.32)
      let targetY = 1.34;
      if (t < 32.4) {
        targetY = THREE.MathUtils.lerp(1.34, 0.42, smoothSeg(t, 29.8, 32.4));
      } else if (t < 35.4) {
        targetY = THREE.MathUtils.lerp(0.42, 2.26, smoothSeg(t, 32.4, 35.4));
      } else if (t < 37.8) {
        targetY = THREE.MathUtils.lerp(2.26, 1.32, smoothSeg(t, 35.4, 37.8));
      } else {
        targetY = 1.32 + Math.sin((t - 37.8) * 1.4) * 0.025;
      }

      yaw = doorYaw;
      pitch = Math.atan2(targetY - eyeY, horizDist);
    }

    // --- 4. Slow Hesitant Crack -> Calm, Natural Normal-Speed Door Opening ---
    let knobTwist = 0.0;
    let openFraction = 0.0;
    let doorIsMoving = false;

    if (t >= 15.25 && t < 16.20) {
      knobTwist = smoothSeg(t, 15.25, 16.05);
      if (!isInitial && !this._knobPlayed && knobTwist > 0.25) {
        this._knobPlayed = true;
        if (!this.silentMode && this.audio) this.audio.playDoorKnob();
      }
    } else if (t >= 16.20 && t < 18.60) {
      // Slow, gentle curious crack open (0% -> 20% over 2.4s)
      knobTwist = 1.0 - smoothSeg(t, 17.6, 18.6) * 0.4;
      openFraction = smoothSeg(t, 16.20, 18.60) * 0.20;
      doorIsMoving = true;

      if (!isInitial && !this._creakStarted) {
        this._creakStarted = true;
        if (!this.silentMode && this.audio) this.audio.startDoorMotion("open");
      }
      if (!isInitial && this.water && t - this._lastRippleT > 0.48) {
        this._lastRippleT = t;
        const ang = openFraction * this.door.maxOpenAngle;
        this.water.spawnRipple(0.512 - Math.cos(ang) * 0.78, -0.015 + Math.sin(ang) * 0.78, 0.40);
      }
    } else if (t >= 18.60 && t < 21.45) {
      // Smooth, natural, normal-speed swing open (20% -> 90% over 2.8s — calm & graceful, NOT fast!)
      knobTwist = 0.6 * (1.0 - smoothSeg(t, 18.60, 19.40));
      openFraction = 0.20 + smoothSeg(t, 18.60, 21.40) * 0.70;
      doorIsMoving = t < 21.40;

      if (!isInitial && this.water && t - this._lastRippleT > 0.36) {
        this._lastRippleT = t;
        const ang = openFraction * this.door.maxOpenAngle;
        this.water.spawnRipple(0.512 - Math.cos(ang) * 0.78, -0.015 + Math.sin(ang) * 0.78, 0.56);
      }
    } else if (t >= 21.45) {
      openFraction = 0.90;
      knobTwist = 0.0;
      if (!isInitial && this._creakStarted && !this._creakStopped) {
        this._creakStopped = true;
        if (!this.silentMode && this.audio) this.audio.stopDoorMotion();
      }
    }

    // Apply door rig pivots
    this.door.openFraction = openFraction;
    this.door.knobTwist = knobTwist;
    this.door.isMoving = doorIsMoving;
    if (this.door.hingePivot) {
      this.door.hingePivot.rotation.y = this.door.baseHingeRotY + openFraction * this.door.maxOpenAngle;
    }
    if (this.door.handlePivot) {
      this.door.handlePivot.rotation.z = this.door.baseKnobRotZ + knobTwist * this.door.maxKnobAngle;
    }

    // Apply camera transform
    this.camera.position.set(x + bobX, eyeY, z);
    this._euler.set(pitch, yaw, 0, "YXZ");
    this.camera.quaternion.setFromEuler(this._euler);
    this.camera.updateMatrixWorld();

    if (this.player) {
      this.player.pos.set(x, 0, z);
    }

    return doorIsMoving;
  }
}
