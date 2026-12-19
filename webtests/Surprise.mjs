// Use one instance per editor session. No requests, billing, storage or automatic submission.
export const ideas = {
  video: [
    "A red paper boat turns slowly in a forest pool. Track it at water level as one pine needle lands beside it and the reflection of the trees breaks apart.",
    "A laundromat at midnight. Hold the camera still as a tumbling blue shirt briefly reveals a tiny ocean behind the circular glass.",
    "A white horse runs through teal surf. Follow its shoulder as the spray turns silver in the last light.",
    "A rainy mountain bend at dusk. Follow a black coupe from just above the road as its red reflections stretch around the corner.",
    "An astronaut wipes dust from a helmet visor. Move closer until the reflection of a sunlit meadow fills the frame.",
    "A dancer spins once in a bare studio. Her black silk sleeve keeps circling after she stops. High contrast monochrome.",
    "A night train passes a bedroom window. Its moving light reveals a different season on the wall with every carriage.",
    "From beneath the water, watch a swimmer glide through the reflection of the full moon. Follow the trail of bubbles upward.",
    "A match flares in a dark kitchen. Pull focus from the flame to the tiny birthday cake waiting on the counter.",
    "A woman on a rooftop lifts her face to a stripe of sunset. Stay close as wind carries her red scarf across the lens.",
    "Follow a rolling orange across a quiet market floor. A small dog steps into frame and gently stops it with one paw.",
    "A glass perfume bottle catches a beam of morning light. Slowly orbit it as a rainbow moves across a wall of pale plaster."
  ],
  image: [
    "An empty Austin motel pool at blue hour, a single yellow chair reflected in the water, quiet 35mm photograph with a low horizon.",
    "A black cat sitting in a square of orange afternoon light on a cobalt staircase. Graphic shapes, soft film grain, shot from above.",
    "Close portrait of a violin maker at a workbench. Fine curls of maple fill the foreground, window light on the hands, shallow focus.",
    "An ivory perfume bottle on wet obsidian, one red poppy, crisp rim light, editorial still life with deep shadows.",
    "A tiny observatory built into a pear, brass telescope emerging from its peel. Detailed natural history engraving on cream paper.",
    "A wide aerial photograph of salt flats after rain. One small silver trailer sits at the boundary between sky and reflection.",
    "Silhouette of a heron beneath an enormous peach moon. Two color screen print, visible paper fibers, generous negative space.",
    "A transparent grand piano half buried in snow, warm cabin windows in the distance, twilight in a quiet alpine valley.",
    "A portrait seen through a rain streaked taxi window, amber city lights, a sharp eye behind soft reflections.",
    "Midcentury reading room in a desert canyon, walnut shelves, sandstone walls, one pool of late sunlight. Architectural editorial.",
    "A tiny porcelain whale balanced on a blue teacup in an antique shop. Soft light through frosted glass, tactile detail.",
    "A silver boot full of wildflowers on a dusty dance floor. Direct flash, warm wood, candid country music album cover."
  ],
  music: [
    "A slow desert waltz with brushed snare, bowed bass and one lonely pedal steel line. Instrumental, warm tape sound.",
    "Nocturnal house groove at 116 BPM, rounded bass, glassy chords and a muted kick. Leave space between the notes.",
    "A gentle piano motif answered by a small string ensemble. Let the final chord hang in the air. No vocals.",
    "Dusty breakbeat under a clean electric guitar riff. A short analog synth phrase answers the guitar every other bar.",
    "Soft nylon guitar and hand percussion in a swaying rhythm. Keep it intimate, like a trio playing in a small courtyard.",
    "An airy instrumental score built from a low cello pulse, rippling harp and distant French horn."
  ],
  sound: [
    "Rain on a tin porch roof, close drops on a windowsill, distant thunder rolling from left to right. No music.",
    "A heavy theater curtain sweeps open. The fabric settles and one floorboard creaks in the empty hall.",
    "A bicycle coasts past on wet pavement. Let the freewheel clicks fade into a quiet street.",
    "A vintage camera winds, the shutter snaps, then a small metal lever returns with a soft click.",
    "An ocean wave retreats through smooth stones, close textured rattling against distant surf.",
    "The door of a corner coffee shop opens, a bell rings twice and a cup settles on its saucer."
  ],
  speech: [
    "By the time we reached the lake, the moon was already waiting for us.",
    "The last train left at midnight. At twelve fifteen, its lights came back.",
    "Somewhere in that box is a photograph of the first night we met.",
    "You can tell how close you are to home by the sound of the gravel.",
    "Every morning at six, the whole street smells like cinnamon.",
    "I thought the old radio was broken. Then it started playing our song."
  ],
  audio: [
    "A soft rhythm emerges from the tick of an old clock, with a low warm tone underneath.",
    "Distant ocean waves and a quiet rising note that fades with the tide.",
    "A glass chime rings in a large room. Let the soft overtones dissolve into silence.",
    "Gentle rain on a window with a sparse, delicate piano melody.",
    "A low pulse beneath the soft flutter of a curtain in a summer breeze.",
    "A single acoustic guitar chord echoing through a quiet station at dawn."
  ],
  reference: [
    "Keep the main subject and its distinctive details. Use a tight composition, soft window light and a rich charcoal background.",
    "Preserve the subject and its proportions. Frame it in an amber reflection through a rain speckled window.",
    "Keep the original subject recognizable. Place it in a pool of cool moonlight with a narrow line of warm light along one edge.",
    "Preserve the reference details. Compose a wide frame with the subject slightly off center and deep layers of atmospheric haze.",
    "Keep the shape, texture and colors of the subject intact. Use clean studio light and a soft shadow on pale stone.",
    "Match the reference subject faithfully. Frame it with blurred green leaves and late afternoon light."
  ]
};
export function createSurprise(random = Math.random) {
  const bags = new Map();
  let last;
  return function next({mode, audioKind, visualReference = false, maxLength = Infinity, current = "", eligible = () => true}) {
    if (!['video','image','audio'].includes(mode)) throw Error('Map to a supported composer mode first');
    const key = mode === 'audio' ? (['music','sound','speech'].includes(audioKind) ? audioKind : 'audio')
      : visualReference ? 'reference' : mode;
    const candidates = ideas[key].filter(s => s.length <= maxLength && eligible(s));
    const valid = candidates.filter(s => s !== current.trim() && s !== last);
    if (!valid.length) return null; // Caller can provide a shorter idea or a clear explanation.
    let bag = (bags.get(key) || []).filter(s => valid.includes(s));
    if (!bag.length) bag = [...valid];
    last = bag.splice(Math.floor(random() * bag.length), 1)[0];
    bags.set(key, bag);
    return last;
  };
}
