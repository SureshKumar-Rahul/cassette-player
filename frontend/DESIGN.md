```markdown
# Design System Documentation

## 1. Overview & Creative North Star: "The Synthesized Archive"

This design system is built upon the tension between nostalgic tactile hardware and the ethereal nature of artificial intelligence. We are moving away from the "flat" web and entering a space of **Neon Skeuomorphism**. Our North Star is the concept of a high-end, futuristic recording studio where physical media meets digital light.

The layout rejects the rigid, boxy constraints of standard SaaS platforms. Instead, we embrace **Intentional Asymmetry**—treating the interface as a physical console. We utilize deep tonal shifts, glowing accents, and skeuomorphic "cassette" metaphors to evoke a sense of high-fidelity craftsmanship. The experience should feel like operating a piece of premium, "over-engineered" hardware from a future that never was.

---

## 2. Colors & Surface Logic

Our palette is grounded in the shadows, using **Onyx (#121212)** and **Charcoal (#1E1E1E)** to create a deep, immersive canvas. The accents—**Neon Cyan** and **Neon Magenta**—are not just colors; they are light sources.

### The "No-Line" Rule
Standard UI relies on 1px borders to separate content. In this system, **solid 1px borders are strictly prohibited.** Boundaries must be defined through:
1.  **Tonal Shifts:** Placing a `surface-container-high` card on a `surface` background.
2.  **Edge Illumination:** Using a subtle inner-glow or a `primary` gradient to define the top edge of a component, mimicking light hitting a physical bevel.

### Surface Hierarchy & Nesting
We use the Material Design surface tiers to define importance and physical "height":
*   **Deepest Level (`surface-container-lowest`):** Used for the main workspace background.
*   **The "Rack" (`surface-container-low`):** Used for the fixed-width sidebar to ground the navigation.
*   **The "Media" (`surface-container-high`):** Used for interactive components like the cassette cards.
*   **Active Overlays (`surface-bright`):** Used for modals or tooltips that require immediate attention.

### Glass & Texture
Floating elements, such as the chat interface, should utilize **Glassmorphism**. Combine `surface-variant` at 40-60% opacity with a `backdrop-filter: blur(20px)`. To add "soul," incorporate a subtle film grain or noise texture overlay (approx. 2% opacity) across the entire UI to prevent the gradients from feeling too digital and sterile.

---

## 3. Typography: The Brutalist/Humanist Contrast

We pair the technical, wide apertures of **Space Grotesk** with the refined, humanist precision of **Manrope**.

*   **Display & Headlines (Space Grotesk):** These should feel like labels on a piece of vintage hardware. Use `display-lg` for hero moments with tight letter-spacing. This conveys the "Retro-Futuristic" authority.
*   **Body & UI (Manrope):** All functional text uses Manrope. It provides the necessary readability for complex AI interactions. 
*   **Labels (Space Grotesk):** Use `label-md` in all-caps for metadata, mimicking the printed text on a cassette tape shell.

---

## 4. Elevation & Depth: Tonal Layering

Shadows in this system are not gray; they are colored. We use **Ambient Shadows** to create lift.

*   **The Layering Principle:** Rather than using a drop shadow, elevate a card by moving it from `surface-container-low` to `surface-container-highest`. 
*   **Neon Underglow:** For "floating" active elements, use a diffused glow instead of a shadow. A `primary` (#00FFFF) glow with a 20px blur at 15% opacity creates a "levitating" light effect.
*   **The "Ghost Border" Fallback:** If visual separation is struggling in high-density areas, use a "Ghost Border"—the `outline-variant` token at 15% opacity. This provides a structural hint without breaking the organic flow of the design.

---

## 5. Components

### Skeuomorphic 'Cassette' Cards
These are the signature elements. 
*   **Structure:** Use `surface-container-highest` for the "shell." 
*   **Detailing:** Use `secondary` (#FF00FF) for the "tape label" area. 
*   **Interaction:** On hover, the "reels" (abstracted circular shapes) should rotate subtly, and the card should transition to a `surface-bright` state with a Cyan glow.
*   **Spacing:** Use `xl` (0.75rem) roundedness for the outer shell to give it a molded plastic feel.

### Fluid Chat Interface
The chat area should feel like an endless stream of data.
*   **Layout:** Asymmetric. User messages lean right; AI responses lean left. 
*   **Bubble Style:** No bubbles. Use vertical white space and subtle `surface-container-low` backgrounds to distinguish messages.
*   **Glassmorphism:** The main chat container should be semi-transparent, allowing the "cassette" cards in the background to be softly visible as the user scrolls.

### Pill-Shaped Input Field
*   **Geometry:** Use `full` (9999px) roundedness.
*   **Visual State:** The background is `surface-container-lowest`. 
*   **Focus State:** Instead of a border, the input glows with a `primary` (Neon Cyan) "outer-halo" effect using a 4px blur.
*   **Text:** Placeholder text should use `on-surface-variant` at 50% opacity.

### Fixed-Width Sidebar
*   **Width:** Exactly 280px.
*   **Style:** A vertical "tape rack." 
*   **Dividers:** Forbidden. Use 24px of vertical spacing between navigation groups. Active states are indicated by a Neon Magenta (`secondary`) vertical bar on the far left.

---

## 6. Do’s and Don’ts

### Do
*   **Do** use gradients for CTA buttons. Transition from `primary` to `primary-fixed-dim` to create a 3D glass button effect.
*   **Do** embrace negative space. Let the deep blacks of the `onyx` background breathe.
*   **Do** use Neon Cyan for "Success/Active" and Neon Magenta for "Action/Recording."

### Don’t
*   **Don’t** use 100% opaque, high-contrast borders. It kills the "synth-wave" immersion.
*   **Don’t** use standard Material or Tailwind shadows. Every shadow must be tinted or replaced by a tonal shift.
*   **Don’t** use sharp corners. Our roundedness scale (from `sm` to `xl`) is designed to mimic the injection-molded plastic of the 80s.
*   **Don’t** use pure white (#FFFFFF) for body text. Use `on-surface` (#e5e2e1) to reduce eye strain against the dark background.

---

## 7. Director's Final Note
This system is about **vibe and precision.** Every pixel should feel like it was placed by a sound engineer. If the interface feels too "digital," add more blur and deeper tonal nesting. If it feels too "retro," sharpen the Space Grotesk typography and increase the Neon Cyan luminance. Balance the hardware with the light.```