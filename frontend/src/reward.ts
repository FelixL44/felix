// Kleine Belohnungen beim Lernen: Töne und Konfetti. Die Töne erzeugt der Browser selbst (Web Audio):
// keine Sounddateien, keine Lizenzen, kein Internet.

export type Sound = 'pling' | 'glocke' | 'marimba' | 'retro' | 'off'
export const SOUNDS: [Sound, string][] = [
  ['pling', 'Pling – hell und kurz'],
  ['glocke', 'Glöckchen – klingt nach'],
  ['marimba', 'Marimba – weich und warm'],
  ['retro', 'Retro – wie ein Videospiel (Standard)'],
  ['off', 'Aus'],
]

// Klangfarbe: Wellenform, Obertöne (Vielfaches der Tonhöhe, Lautstärke) und wie schnell der Ton verklingt
type Timbre = { wave: OscillatorType; partials: [number, number][]; decay: number }
const TIMBRES: Record<Exclude<Sound, 'off'>, Timbre> = {
  pling: { wave: 'sine', partials: [[1, 1]], decay: 0.35 },
  glocke: { wave: 'sine', partials: [[1, 1], [2.76, 0.35], [5.4, 0.12]], decay: 1.1 },
  marimba: { wave: 'sine', partials: [[1, 1], [3.93, 0.25]], decay: 0.3 },
  retro: { wave: 'square', partials: [[1, 0.45]], decay: 0.14 }, // Rechteck klingt lauter als Sinus, darum leiser
}
// [Tonhöhe in Hz, Einsatz in s]: „richtig“ = zwei Töne aufwärts, „geschafft“ = C-Dur-Akkord gebrochen
const MELODIES = {
  right: [[1318.5, 0], [1760, 0.09]],
  done: [[523.25, 0], [659.25, 0.11], [783.99, 0.22], [1046.5, 0.33], [1318.5, 0.44]],
} satisfies Record<string, [number, number][]>

let current: Sound = 'retro' // setzt App.tsx aus den Einstellungen
let audio: AudioContext | null = null

export function setSound(sound: Sound) {
  current = sound
}

export function play(melody: keyof typeof MELODIES, sound: Sound = current) {
  if (sound === 'off') return
  try {
    audio ??= new AudioContext() // erst beim ersten Ton: Browser erlauben Klang nur nach einem Klick oder Tastendruck
    if (audio.state === 'suspended') audio.resume()
    const { wave, partials, decay } = TIMBRES[sound]
    const master = audio.createGain()
    master.gain.value = 0.18
    master.connect(audio.destination)
    for (const [frequency, at] of MELODIES[melody]) {
      const start = audio.currentTime + at
      for (const [ratio, volume] of partials) {
        const osc = audio.createOscillator()
        const envelope = audio.createGain()
        osc.type = wave
        osc.frequency.value = frequency * ratio
        envelope.gain.setValueAtTime(0.0001, start)
        envelope.gain.exponentialRampToValueAtTime(volume, start + 0.008)
        envelope.gain.exponentialRampToValueAtTime(0.0001, start + decay)
        osc.connect(envelope).connect(master)
        osc.start(start)
        osc.stop(start + decay + 0.05)
      }
    }
  } catch {
    // ohne Ton weiter: Lernen geht auch leise
  }
}

/** Beide Melodien nacheinander, zum Anhören in den Einstellungen. */
export function preview(sound: Sound) {
  play('right', sound)
  setTimeout(() => play('done', sound), 600)
}

const COLORS = ['#7845CC', '#00F5D4', '#FFB020', '#FF5C8A', '#4C8DFF']

/** Konfetti aus der Bildschirmmitte; nicht bei „Bewegung reduzieren“ in den Systemeinstellungen. */
export function confetti() {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return
  for (let i = 0; i < 90; i++) {
    const piece = document.createElement('div')
    const x = (Math.random() - 0.5) * 700
    const up = -120 - Math.random() * 260
    const turn = (Math.random() - 0.5) * 1080
    piece.style.cssText = `position:fixed;left:50vw;top:42vh;z-index:60;width:8px;height:12px;border-radius:2px;pointer-events:none;background:${COLORS[i % COLORS.length]}`
    document.body.append(piece)
    piece.animate(
      [
        { transform: 'translate(0, 0) rotate(0deg)' },
        { transform: `translate(${x * 0.6}px, ${up}px) rotate(${turn / 2}deg)`, offset: 0.25 },
        { transform: `translate(${x}px, 70vh) rotate(${turn}deg)` },
      ],
      { duration: 1600 + Math.random() * 1000, delay: Math.random() * 200, easing: 'ease-out', fill: 'backwards' },
    ).onfinish = () => piece.remove()
  }
}
