import gsap from 'gsap';

/**
 * Animates hero telemetry blocks and numeric KPI readouts using GSAP,
 * respecting prefers-reduced-motion.
 */
export function animateHeroEntrance(containerEl) {
  if (!containerEl) return () => {};

  const prefersReduced =
    typeof window !== 'undefined' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  if (prefersReduced) return () => {};

  const ctx = gsap.context(() => {
    gsap.from('.gsap-hero-reveal', {
      y: 18,
      opacity: 0,
      duration: 0.55,
      stagger: 0.07,
      ease: 'power3.out',
      clearProps: 'transform,opacity',
    });

    gsap.from('.gsap-horizon-line', {
      scaleX: 0,
      transformOrigin: 'left center',
      duration: 0.75,
      ease: 'power2.out',
      clearProps: 'transform',
    });

    document.querySelectorAll('.gsap-count-up').forEach((node) => {
      const target = Number(node.getAttribute('data-target'));
      const decimals = Number(node.getAttribute('data-decimals') || 0);
      if (Number.isNaN(target)) return;

      const counter = { val: 0 };
      gsap.to(counter, {
        val: target,
        duration: 0.85,
        ease: 'power2.out',
        onUpdate: () => {
          node.textContent = decimals > 0 ? counter.val.toFixed(decimals) : Math.round(counter.val).toLocaleString();
        },
      });
    });
  }, containerEl);

  return () => ctx.revert();
}
