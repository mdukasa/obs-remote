// A pretend OBS for the browser smoke test (tests/test_smoke.py): replaces WebSocket before the app loads and
// answers obs-websocket v5 requests from the made-up venue below. Every request the app sends is kept in
// window.__sent as {t: requestType, d: requestData}; page errors and CSP violations in window.__errors.
// Based on obs-remote-assets/tools/fake-obs.js (the README screenshots), without the pictures.
(() => {
  window.__sent = [];
  window.__errors = [];
  addEventListener("error", e => window.__errors.push("error: " + e.message));
  addEventListener("unhandledrejection", e => window.__errors.push("rejection: " + (e.reason && e.reason.message || e.reason)));
  document.addEventListener("securitypolicyviolation", e => window.__errors.push("CSP: " + e.violatedDirective + " " + e.blockedURI));
  localStorage.setItem("obsr.pw", JSON.stringify("demo"));
  localStorage.setItem("obsr.dev", JSON.stringify("cam1"));
  const PIXEL = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=";
  const scenes = ["Main camera", "Wide shot", "Slides", "Speaker + slides", "Break", "Ending"];
  const devs = [{ device: "cam1", source: "CAM 1", name: "ONVIF PTZ Control" }, { device: "cam2", source: "CAM 2", name: "VISCA over IP PTZ Control" }];
  const items = { "Main camera": ["CAM 1", "Lectern mic"], "Wide shot": ["CAM 2", "Lectern mic", "Radio mic"] };
  const audio = ["Mic/Aux", "Desktop Audio", "Lectern mic", "Radio mic"];
  const ptz = req => {
    if (req === "ptz_list_devices") return { devices: devs };
    if (req === "ptz_get_state") return { state: { connected: true, features: { zoom: true, focus: true, autofocus: true }, focus_af_enabled: true } };
    if (req === "ptz_preset_get_list") return { return: { order: [{ id: "local:1" }], presets: { "local:1": { id: "local:1", name: "Lectern", store: "local" } } } };
    return {};
  };
  const answer = (t, d) => {
    switch (t) {
      case "GetSceneList": return { scenes: scenes.map((n, i) => ({ sceneName: n, sceneIndex: scenes.length - 1 - i })), currentProgramSceneName: "Main camera", currentPreviewSceneName: "Wide shot" };
      case "GetStudioModeEnabled": return { studioModeEnabled: true };
      case "GetCurrentSceneTransition": return { transitionName: "Fade", transitionDuration: 300 };
      case "GetSceneTransitionList": return { transitions: [{ transitionName: "Cut", transitionKind: "cut_transition" }, { transitionName: "Fade", transitionKind: "fade_transition" }] };
      case "GetStreamStatus": return { outputActive: false, outputTimecode: "00:00:00.000" };
      case "GetRecordStatus": return { outputActive: false, outputPaused: false, outputTimecode: "00:00:00.000" };
      case "GetStats": return Object.assign({ cpuUsage: 5, activeFps: 25, renderSkippedFrames: 0, renderTotalFrames: 0, outputSkippedFrames: 0, outputTotalFrames: 0, availableDiskSpace: 500000 }, window.__stats ? window.__stats() : {});
      case "GetInputList": return { inputs: [...audio.map(n => ({ inputName: n, inputKindCaps: 2, unversionedInputKind: "wasapi_input_capture" })),
        { inputName: "CAM 1", inputKindCaps: 1 }, { inputName: "CAM 2", inputKindCaps: 1 }] };
      case "GetSpecialInputs": return { desktop1: "Desktop Audio", mic1: "Mic/Aux" };
      case "GetInputMute": return { inputMuted: d.inputName === "Radio mic" };
      case "GetInputVolume": return { inputVolumeMul: 1, inputVolumeDb: 0 };
      case "GetInputAudioMonitorType": return { monitorType: d.inputName === "Lectern mic" ? "OBS_MONITORING_TYPE_MONITOR_AND_OUTPUT" : "OBS_MONITORING_TYPE_NONE" };
      case "GetSceneItemList": return { sceneItems: (items[d.sceneName] || []).map(n => ({ sourceName: n, sceneItemEnabled: true, sourceType: "OBS_SOURCE_TYPE_INPUT" })) };
      case "GetSourceActive": return { videoActive: true, videoShowing: true };
      case "GetSourceFilterList": return { filters: [{ filterKind: "ca.secretlab.obs-ptz.onvif", filterSettings: { pan_speed_max: 1, tilt_speed_max: 1 } }] };
      case "GetPersistentData": return { slotValue: null };
      case "GetProfileParameter": return { parameterValue: null };
      case "GetSceneCollectionList": return { currentSceneCollectionName: "Main Hall", sceneCollections: ["Main Hall"] };
      case "GetVersion": return { obsVersion: "32.2.2" };
      case "GetMonitorList": return { monitors: [] };
      case "GetSourceScreenshot": return { imageData: PIXEL };
      case "CallVendorRequest":
        if (d.vendorName === "obs-ptz") return { responseData: ptz(d.requestType) };
        if (d.vendorName === "AdvancedSceneSwitcher") return { responseData: { isRunning: false } };
        throw { code: 600, comment: "No vendor" };
    }
    return {};
  };
  class FakeWS {
    constructor() { this.readyState = 0; setTimeout(() => { this.readyState = 1; this.msg({ op: 0, d: { rpcVersion: 1 } }) }, 10) }
    msg(o) { this.onmessage && this.onmessage({ data: JSON.stringify(o) }) }
    send(s) {
      const m = JSON.parse(s);
      if (m.op === 1) { setTimeout(() => this.msg({ op: 2, d: {} }), 5); return }
      if (m.op !== 6) return;
      const { requestType: t, requestId, requestData } = m.d;
      window.__sent.push({ t, d: requestData || {} });
      let st = { result: true, code: 100 }, data;
      try { data = answer(t, requestData || {}) } catch (e) { st = { result: false, code: e.code || 500, comment: e.comment } }
      setTimeout(() => this.msg({ op: 7, d: { requestType: t, requestId, requestStatus: st, responseData: data } }), 3);
    }
    close() {}
  }
  window.WebSocket = FakeWS;
})();
