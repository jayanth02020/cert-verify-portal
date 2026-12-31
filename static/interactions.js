/**
 * interactions.js — CertChain Interactive Engine
 * Provides scroll interactions, page-to-page transitions, card spotlights,
 * copy-to-clipboard helpers, and parallax lighting effects.
 * Pure Client Interaction Layer — Zero Backend Modifications
 */

document.addEventListener('DOMContentLoaded', () => {
    initScrollProgressBar();
    initPageTransitions();
    initScrollReveal();
    initCardSpotlight();
    initCopyableCode();
    initParallaxLighting();
});

/**
 * 1. Top Luminous Scroll Progress Indicator
 */
function initScrollProgressBar() {
    let bar = document.getElementById('scroll-progress');
    if (!bar) {
        bar = document.createElement('div');
        bar.id = 'scroll-progress';
        document.body.prepend(bar);
    }

    const updateProgress = () => {
        const scrollTop = window.scrollY || document.documentElement.scrollTop;
        const docHeight = document.documentElement.scrollHeight - document.documentElement.clientHeight;
        const progress = docHeight > 0 ? (scrollTop / docHeight) * 100 : 0;
        bar.style.width = `${progress}%`;
    };

    window.addEventListener('scroll', updateProgress, { passive: true });
    updateProgress();
}

/**
 * 2. Immersive Page-to-Page Transitions
 * Intercepts internal links to perform a sleek exit transition before navigating.
 */
function initPageTransitions() {
    document.body.classList.add('page-ready');

    const internalLinks = document.querySelectorAll('a[href]:not([target="_blank"]):not([href^="#"]):not([href^="javascript:"]):not([download])');

    internalLinks.forEach(link => {
        link.addEventListener('click', e => {
            const href = link.getAttribute('href');
            if (!href) return;

            // Don't intercept if modifier keys pressed or external domain
            if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
            try {
                const targetUrl = new URL(link.href, window.location.href);
                if (targetUrl.origin !== window.location.origin) return; // external link
            } catch (err) {
                return;
            }

            e.preventDefault();

            // Trigger top loading bar animation
            const bar = document.getElementById('scroll-progress');
            if (bar) {
                bar.classList.add('loading-pulse');
                bar.style.width = '85%';
            }

            // Trigger exit animation
            document.body.classList.add('page-exit');

            setTimeout(() => {
                window.location.href = href;
            }, 160);
        });
    });

    // Reset exit animation on back/forward browser navigation (bfcache)
    window.addEventListener('pageshow', (event) => {
        document.body.classList.remove('page-exit');
        document.body.classList.add('page-ready');
        const bar = document.getElementById('scroll-progress');
        if (bar) {
            bar.classList.remove('loading-pulse');
            bar.style.width = '0%';
        }
    });
}

/**
 * 3. Scroll Reveal Interactions (IntersectionObserver)
 * Smoothly cascades cards, stats, and table rows into view.
 */
function initScrollReveal() {
    const revealTargets = document.querySelectorAll('.card, .cert-card-layout, .stat-item, .stats-strip, .hero-title, .hero-subtitle, .table-responsive, [data-reveal]');

    if (!('IntersectionObserver' in window)) {
        revealTargets.forEach(el => el.classList.add('revealed'));
        return;
    }

    const observer = new IntersectionObserver((entries, obs) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.classList.add('revealed');
                obs.unobserve(entry.target);
            }
        });
    }, {
        threshold: 0.08,
        rootMargin: '0px 0px -40px 0px'
    });

    revealTargets.forEach((el, index) => {
        el.classList.add('reveal-on-scroll');
        if (!el.style.transitionDelay) {
            el.style.transitionDelay = `${(index % 4) * 0.06}s`;
        }
        observer.observe(el);
    });
}

/**
 * 4. Interactive Card Spotlight (Mouse-tracking radial glow)
 */
function initCardSpotlight() {
    const cards = document.querySelectorAll('.card, .cert-card-layout');

    cards.forEach(card => {
        card.addEventListener('mousemove', e => {
            const rect = card.getBoundingClientRect();
            const x = e.clientX - rect.left;
            const y = e.clientY - rect.top;
            card.style.setProperty('--mouse-x', `${x}px`);
            card.style.setProperty('--mouse-y', `${y}px`);
        });
    });
}

/**
 * 5. Interactive Copy-to-Clipboard for Ethereum Wallets and SHA-256 Hashes
 */
function initCopyableCode() {
    const codeElements = document.querySelectorAll('code, .hash-code');

    codeElements.forEach(code => {
        const text = (code.getAttribute('title') || code.textContent || '').trim();
        if (!text.startsWith('0x') && text.length < 16) return;

        code.classList.add('copyable');
        code.setAttribute('title', 'Click to copy to clipboard');

        code.addEventListener('click', async () => {
            try {
                await navigator.clipboard.writeText(text);
                showToast(`✓ Copied: ${text.slice(0, 10)}...${text.slice(-6)}`);
                code.classList.add('copied');
                setTimeout(() => code.classList.remove('copied'), 1200);
            } catch (err) {
                console.warn('Clipboard write failed:', err);
            }
        });
    });
}

/**
 * Sleek floating toast notification for copy feedback
 */
function showToast(message) {
    let toast = document.getElementById('certchain-toast');
    if (!toast) {
        toast = document.createElement('div');
        toast.id = 'certchain-toast';
        document.body.appendChild(toast);
    }
    toast.textContent = message;
    toast.classList.add('show');
    clearTimeout(toast._timeout);
    toast._timeout = setTimeout(() => {
        toast.classList.remove('show');
    }, 2400);
}

/**
 * 6. Subtle Parallax Effect for Ambient Light Arc & Grid
 */
function initParallaxLighting() {
    const arc = document.querySelector('.hero-arc-bg');
    if (!arc) return;

    let ticking = false;
    window.addEventListener('scroll', () => {
        if (!ticking) {
            window.requestAnimationFrame(() => {
                const scrolled = window.scrollY || document.documentElement.scrollTop;
                arc.style.transform = `translateY(${scrolled * 0.12}px) rotate(${-22 + scrolled * 0.012}deg)`;
                ticking = false;
            });
            ticking = true;
        }
    }, { passive: true });
}
