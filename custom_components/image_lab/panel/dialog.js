const mobileDialog = "(max-width: 870px), (max-height: 500px)";
const dialogAttributes = ["header-title", "header-subtitle", "width", "type", "aria-describedby", "prevent-scrim-close"];
export const dialogStyles = `
  image-lab-dialog:not([hidden]) { display: contents; }
  .image-lab-sheet[open] {
    position: fixed; inset: auto 0 0; display: flex; flex-direction: column;
    width: 100%; max-width: none; max-height: min(90dvh, calc(100dvh - 48px));
    box-sizing: border-box; margin: 0; padding: 0; border: 0; overflow: hidden;
    border-radius: var(--ha-border-radius-xl, 24px) var(--ha-border-radius-xl, 24px) 0 0;
    padding-left: var(--safe-area-inset-left, 0px);
    padding-right: var(--safe-area-inset-right, 0px);
    background: var(--ha-dialog-surface-background, var(--card-background-color));
    color: var(--primary-text-color);
  }
  .image-lab-sheet[open]:not([data-resized]) { max-height: min(72dvh, calc(100dvh - 48px)); }
  .image-lab-sheet::backdrop {
    background: var(--ha-bottom-sheet-scrim-color, var(--mdc-dialog-scrim-color, rgb(0 0 0 / .32)));
  }
  .image-lab-sheet > ha-dialog-header { flex: none; }
  .image-lab-sheet-resize {
    align-self: center; display: grid; place-items: center; flex: none;
    width: 56px; height: 24px; padding: 0; border: 0; background: transparent;
    color: var(--secondary-text-color); cursor: ns-resize; touch-action: none;
  }
  .image-lab-sheet-resize::before {
    content: ""; width: 32px; height: 4px; background: currentColor; border-radius: 2px;
  }
  .image-lab-sheet-resize:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; }
  .image-lab-sheet-body {
    flex: 1; min-height: 0; overflow: auto; overscroll-behavior: contain; padding: 20px;
  }
  .image-lab-sheet-body:last-child {
    padding-block-end: max(20px, var(--safe-area-inset-bottom, 0px));
  }
  .image-lab-sheet-footer {
    flex: none; border-top: 1px solid var(--divider-color);
    padding: 12px 20px max(12px, var(--safe-area-inset-bottom, 0px));
  }`;
function resizeSheet(sheet, handle) {
    const maxHeight = () => Math.min(innerHeight * 0.9, innerHeight - 48);
    let initialHeight;
    const collapsedHeight = () => initialHeight ??= sheet.getBoundingClientRect().height;
    const setHeight = (height) => {
        const maximum = maxHeight();
        const initial = collapsedHeight();
        const minimum = Math.min(initial, maximum * 0.48);
        const next = Math.min(maximum, Math.max(minimum, height));
        sheet.dataset.resized = "";
        sheet.style.height = `${next}px`;
        handle.setAttribute("aria-expanded", String(next > Math.min(initial, maximum) + 1));
    };
    handle.setAttribute("aria-expanded", "false");
    let drag;
    let dragged = false;
    handle.addEventListener("pointerdown", event => {
        if (event.button !== 0 || drag)
            return;
        dragged = false;
        drag = { pointer: event.pointerId, top: event.clientY, height: sheet.getBoundingClientRect().height };
        handle.setPointerCapture(event.pointerId);
    });
    handle.addEventListener("pointermove", event => {
        if (!drag || drag.pointer !== event.pointerId)
            return;
        const distance = drag.top - event.clientY;
        if (!dragged && Math.abs(distance) < 4)
            return;
        dragged = true;
        setHeight(drag.height + distance);
    });
    handle.addEventListener("lostpointercapture", () => { drag = undefined; });
    handle.addEventListener("click", event => {
        if (event.detail && dragged)
            return;
        if (handle.getAttribute("aria-expanded") === "false") {
            setHeight(maxHeight());
            return;
        }
        initialHeight = undefined;
        delete sheet.dataset.resized;
        sheet.style.removeProperty("height");
        handle.setAttribute("aria-expanded", "false");
    });
}
// Move the existing content so its listeners and form values survive a dialog open or close.
class ImageLabDialog extends HTMLElement {
    static observedAttributes = ["open", "inert", ...dialogAttributes];
    surface;
    titleElement;
    subtitle;
    connectedCallback() {
        this.hidden = true;
        if (this.hasAttribute("open"))
            this.show();
    }
    disconnectedCallback() {
        this.unmount();
    }
    attributeChangedCallback(name, before, value) {
        if (!this.isConnected || before === value)
            return;
        if (name !== "open") {
            this.updateSurface();
        }
        else if (value !== null) {
            if (this.surface)
                this.surface.element.setAttribute("open", "");
            else
                this.show();
        }
        else if (this.surface?.element instanceof HTMLDialogElement) {
            this.finish(this.surface);
        }
        else {
            this.surface?.element.removeAttribute("open");
        }
    }
    show() {
        const root = this.getRootNode();
        const narrow = root instanceof ShadowRoot && root.host.hasAttribute("narrow");
        const content = Array.from(this.childNodes);
        this.hidden = false;
        if (this.getAttribute("type") !== "alert" && (narrow || matchMedia(mobileDialog).matches)) {
            this.showSheet(content);
        }
        else {
            this.showDialog(content);
        }
    }
    showDialog(content) {
        const element = document.createElement("ha-dialog");
        const surface = this.surface = { element, content };
        this.updateSurface();
        element.addEventListener("opened", event => {
            if (event.target !== element)
                return;
            const webAwesome = element.shadowRoot?.querySelector("wa-dialog");
            const dialog = webAwesome?.shadowRoot?.querySelector("dialog");
            if (!dialog)
                return;
            const title = element.getAttribute("header-title");
            // Older HA uses a Web Awesome dialog that references its hidden header.
            if (title && dialog.getAttribute("aria-labelledby") === "title" &&
                !webAwesome?.shadowRoot?.getElementById("title")) {
                dialog.removeAttribute("aria-labelledby");
                dialog.setAttribute("aria-label", title);
            }
            const descriptionId = element.getAttribute("aria-describedby");
            const description = descriptionId && element.querySelector(`#${CSS.escape(descriptionId)}`);
            if (description && dialog.ariaDescribedByElements?.length === 0) {
                dialog.ariaDescribedByElements = [description];
            }
        });
        element.addEventListener("closed", event => {
            if (event.target !== element)
                return;
            event.stopPropagation();
            this.finish(surface);
        });
        element.append(...content);
        this.append(element);
        element.setAttribute("open", "");
    }
    get preventDismiss() {
        return this.inert || this.hasAttribute("prevent-scrim-close");
    }
    showSheet(content) {
        const element = document.createElement("dialog");
        element.className = "image-lab-sheet";
        this.surface = { element, content };
        const handle = document.createElement("button");
        handle.className = "image-lab-sheet-resize";
        handle.type = "button";
        handle.setAttribute("aria-label", this.getAttribute("resize-label") ?? "Resize dialog");
        const header = document.createElement("ha-dialog-header");
        header.setAttribute("show-border", "");
        const close = document.createElement("ha-icon-button");
        const closeLabel = this.getAttribute("close-label") ?? "Close";
        close.slot = "navigationIcon";
        close.setAttribute("label", closeLabel);
        close.title = closeLabel;
        const icon = document.createElement("ha-icon");
        icon.setAttribute("icon", "mdi:close");
        icon.setAttribute("aria-hidden", "true");
        close.append(icon);
        close.onclick = () => this.removeAttribute("open");
        this.titleElement = document.createElement("span");
        this.titleElement.slot = "title";
        this.subtitle = document.createElement("span");
        this.subtitle.slot = "subtitle";
        header.append(close, this.titleElement, this.subtitle);
        const body = document.createElement("div");
        body.className = "image-lab-sheet-body";
        const footer = document.createElement("div");
        footer.className = "image-lab-sheet-footer";
        for (const node of content) {
            if (node instanceof HTMLElement && node.slot === "header")
                node.remove();
            else if (node instanceof HTMLElement && node.slot === "footer")
                footer.append(node);
            else
                body.append(node);
        }
        element.append(handle, header, body);
        if (footer.childElementCount)
            element.append(footer);
        element.addEventListener("cancel", event => {
            event.preventDefault();
            if (!this.preventDismiss)
                this.removeAttribute("open");
        });
        const backdrop = (event) => event.target === element && event.clientY < element.getBoundingClientRect().top;
        let pressedBackdrop = false;
        element.addEventListener("pointerdown", event => { pressedBackdrop = backdrop(event); });
        element.addEventListener("click", event => {
            if (pressedBackdrop && backdrop(event) && !this.preventDismiss)
                this.removeAttribute("open");
            pressedBackdrop = false;
        });
        this.updateSurface();
        this.append(element);
        element.showModal();
        resizeSheet(element, handle);
        (element.querySelector("[autofocus]") ?? close).focus({ preventScroll: true });
    }
    updateSurface() {
        const surface = this.surface;
        if (!surface)
            return;
        const { element } = surface;
        if (element instanceof HTMLDialogElement) {
            // showModal() escapes inert ancestors. Lock the actual modal during saves.
            element.inert = this.inert;
            const title = this.getAttribute("header-title") ?? "";
            const subtitle = this.getAttribute("header-subtitle") ?? "";
            this.titleElement.textContent = title;
            this.subtitle.textContent = subtitle;
            this.subtitle.hidden = !subtitle;
            element.setAttribute("aria-label", title);
            const description = this.getAttribute("aria-describedby");
            if (description === null)
                element.removeAttribute("aria-describedby");
            else
                element.setAttribute("aria-describedby", description);
        }
        else {
            for (const name of dialogAttributes) {
                const value = this.getAttribute(name);
                if (value === null)
                    element.removeAttribute(name);
                else
                    element.setAttribute(name, value);
            }
            element.toggleAttribute("prevent-scrim-close", this.preventDismiss);
        }
    }
    finish(surface) {
        if (this.surface !== surface)
            return;
        this.unmount();
        this.removeAttribute("open");
        this.dispatchEvent(new Event("closed"));
    }
    unmount() {
        const surface = this.surface;
        if (!surface)
            return;
        this.surface = undefined;
        if (surface.element instanceof HTMLDialogElement)
            surface.element.close();
        surface.element.remove();
        this.append(...surface.content);
        this.hidden = true;
        this.titleElement = this.subtitle = undefined;
    }
}
if (!customElements.get("image-lab-dialog"))
    customElements.define("image-lab-dialog", ImageLabDialog);
export function createDialog(title, labels) {
    const dialog = document.createElement("image-lab-dialog");
    dialog.setAttribute("header-title", title);
    dialog.setAttribute("close-label", labels.close);
    dialog.setAttribute("resize-label", labels.resizeDialog);
    return dialog;
}
