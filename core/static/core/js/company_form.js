(() => {
  const form = document.querySelector("[data-company-form]");
  if (!form) return;

  const postalCodeInput = form.querySelector("#id_postal_code");
  const postalCodeStatus = form.querySelector("#postal-code-status");
  const logoInput = form.querySelector("#id_logo");
  const logoPreview = form.querySelector("#company-logo-preview");
  const addressFields = {
    id_street: "logradouro",
    id_neighborhood: "bairro",
    id_city: "localidade",
    id_state: "uf",
  };
  const manuallyEdited = new Set();
  let activeRequest;
  let requestedPostalCode = "";
  let logoPreviewUrl;

  Object.keys(addressFields).forEach((fieldId) => {
    const field = form.querySelector(`#${fieldId}`);
    if (field) field.addEventListener("input", () => manuallyEdited.add(fieldId));
  });

  if (postalCodeInput && postalCodeStatus) {
    postalCodeInput.addEventListener("input", () => {
      requestedPostalCode = "";
      if (activeRequest) activeRequest.abort();
      postalCodeStatus.textContent = "";
    });

    postalCodeInput.addEventListener("change", lookupPostalCode);
    postalCodeInput.addEventListener("blur", lookupPostalCode);
  }

  async function lookupPostalCode() {
    const postalCode = postalCodeInput.value.replace(/\D/g, "");
    if (postalCode.length !== 8 || postalCode === requestedPostalCode) return;

    if (activeRequest) activeRequest.abort();
    activeRequest = new AbortController();
    requestedPostalCode = postalCode;
    postalCodeStatus.textContent = "Consultando CEP...";

    try {
      const response = await fetch(
        `https://viacep.com.br/ws/${postalCode}/json/`,
        { signal: activeRequest.signal }
      );
      if (!response.ok) throw new Error("Falha na consulta de CEP.");

      const address = await response.json();
      if (address.erro) {
        requestedPostalCode = "";
        postalCodeStatus.textContent = "CEP não encontrado. Confira ou preencha o endereço manualmente.";
        return;
      }

      Object.entries(addressFields).forEach(([fieldId, addressKey]) => {
        const field = form.querySelector(`#${fieldId}`);
        if (field && !manuallyEdited.has(fieldId)) {
          field.value = address[addressKey] || "";
        }
      });
      postalCodeStatus.textContent = "Endereço preenchido pelo CEP. Confira os dados antes de salvar.";
    } catch (error) {
      if (error.name === "AbortError") return;
      requestedPostalCode = "";
      postalCodeStatus.textContent = "Não foi possível consultar o CEP. Você pode preencher o endereço manualmente.";
    }
  }

  if (logoInput && logoPreview) {
    logoInput.addEventListener("change", () => {
      if (logoPreviewUrl) URL.revokeObjectURL(logoPreviewUrl);

      const [file] = logoInput.files;
      if (!file) {
        logoPreview.hidden = true;
        logoPreview.removeAttribute("src");
        return;
      }

      logoPreviewUrl = URL.createObjectURL(file);
      logoPreview.src = logoPreviewUrl;
      logoPreview.hidden = false;
    });
  }
})();
