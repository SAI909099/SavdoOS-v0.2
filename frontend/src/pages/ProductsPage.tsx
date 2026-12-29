import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useDeferredValue, useState, type FormEvent } from "react";

import { NumericInput } from "../components/NumericInput";
import {
  ApiError,
  addPriceTier,
  archiveProduct,
  createCategory,
  createPackTemplate,
  createProduct,
  createProductVariant,
  deletePriceTier,
  listPackTemplates,
  listCategories,
  listProductVariants,
  listProducts,
  requireAccessToken,
  unarchiveProduct,
  uploadProductImage,
  type Category,
  type PackCompositionLine,
  type ProductVariant,
  type Product,
  type ProductPayload,
} from "../lib/api";
import { t } from "../lib/i18n";
import { formatQuantity } from "../lib/format";
import { formatUzs } from "../lib/money";
import {
  cardClass,
  dangerButtonClass,
  errorBannerClass,
  inputClass,
  labelClass,
  pageTitleClass,
  pillClass,
  primaryButtonClass,
  secondaryButtonClass,
  selectClass,
} from "../lib/ui";

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : t("errorGeneric");
}

function VariantTemplates({ variant }: { variant: ProductVariant }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [compositionText, setCompositionText] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const templatesQuery = useQuery({
    queryKey: ["pack-templates", variant.id],
    queryFn: ({ signal }) => listPackTemplates(requireAccessToken(), variant.id, signal),
  });
  const createMutation = useMutation({
    mutationFn: (composition: PackCompositionLine[]) =>
      createPackTemplate(requireAccessToken(), variant.id, {
        name: name.trim(),
        composition,
      }),
    onSuccess: () => {
      setName("");
      setCompositionText("");
      setFormError(null);
      void queryClient.invalidateQueries({ queryKey: ["pack-templates", variant.id] });
    },
  });
  const submit = () => {
    const composition: PackCompositionLine[] = [];
    const seenSizes = new Set<number>();
    for (const entry of compositionText.split(",")) {
      const match = entry.trim().match(/^(\d+)\s*:\s*(\d+)$/);
      if (!match) {
        setFormError(t("variantsCompositionFormat"));
        return;
      }
      const size = Number(match[1]);
      const pairs = Number(match[2]);
      if (
        !Number.isInteger(size) ||
        size < 1 ||
        size > 100 ||
        !Number.isInteger(pairs) ||
        pairs < 1 ||
        pairs > 32767 ||
        seenSizes.has(size)
      ) {
        setFormError(t("variantsCompositionInvalid"));
        return;
      }
      seenSizes.add(size);
      composition.push({ size, pairs });
    }
    if (!name.trim() || composition.length === 0) {
      setFormError(t("variantsTemplateRequired"));
      return;
    }
    setFormError(null);
    createMutation.mutate(composition);
  };

  return (
    <div className="space-y-2 rounded-xl bg-slate-100 dark:bg-slate-800/60 p-3">
      {templatesQuery.isPending ? (
        <p className="text-xs text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
      ) : templatesQuery.isError ? (
        <p className={errorBannerClass}>{errorText(templatesQuery.error)}</p>
      ) : templatesQuery.data?.length ? (
        <ul className="space-y-1">
          {templatesQuery.data.map((template) => (
            <li key={template.id} className="text-xs text-slate-700 dark:text-slate-200">
              <strong>{template.name}</strong>
              {template.is_locked ? ` · ${t("variantsTemplateLocked")}` : ""}
              <span className="block text-slate-500 dark:text-slate-400">
                {template.composition.map((line) => `${line.size}: ${line.pairs}`).join(" · ")}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-xs text-slate-500 dark:text-slate-400">{t("variantsTemplatesEmpty")}</p>
      )}
      <div className="grid grid-cols-2 gap-2">
        <input
          className={inputClass}
          value={name}
          onChange={(event) => setName(event.target.value)}
          placeholder={t("variantsTemplateName")}
          aria-label={t("variantsTemplateName")}
        />
        <input
          className={inputClass}
          value={compositionText}
          onChange={(event) => setCompositionText(event.target.value)}
          placeholder={t("variantsCompositionPlaceholder")}
          aria-label={t("variantsComposition")}
        />
      </div>
      <button
        type="button"
        className={secondaryButtonClass}
        onClick={submit}
        disabled={createMutation.isPending}
      >
        {createMutation.isPending ? t("commonSaving") : t("variantsAddTemplate")}
      </button>
      {formError || createMutation.isError ? (
        <p className={errorBannerClass}>
          {formError ?? errorText(createMutation.error)}
        </p>
      ) : null}
    </div>
  );
}

function ProductVariants({ product }: { product: Product }) {
  const queryClient = useQueryClient();
  const [color, setColor] = useState("");
  const [sku, setSku] = useState("");
  const [barcode, setBarcode] = useState("");
  const [showForm, setShowForm] = useState(false);
  const variantsQuery = useQuery({
    queryKey: ["product-variants", product.id],
    queryFn: ({ signal }) => listProductVariants(requireAccessToken(), product.id, signal),
  });
  const createMutation = useMutation({
    mutationFn: () =>
      createProductVariant(requireAccessToken(), product.id, {
        color: color.trim(),
        sku: sku.trim(),
        barcode: barcode.trim(),
      }),
    onSuccess: () => {
      setColor("");
      setSku("");
      setBarcode("");
      void queryClient.invalidateQueries({ queryKey: ["product-variants", product.id] });
    },
  });

  return (
    <div className="mt-3 space-y-3 rounded-xl bg-slate-50 dark:bg-slate-900/60 p-3">
      {variantsQuery.isPending ? (
        <p className="text-xs text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
      ) : variantsQuery.isError ? (
        <p className={errorBannerClass}>{errorText(variantsQuery.error)}</p>
      ) : variantsQuery.data?.length ? (
        <div className="space-y-2">
          {variantsQuery.data.map((variant) => (
            <div key={variant.id} className="space-y-2">
              <p className="text-xs font-medium text-slate-800 dark:text-slate-200">
                {variant.color}
                {variant.sku ? ` · ${variant.sku}` : ""}
                {variant.barcode ? ` · ${variant.barcode}` : ""}
              </p>
              <VariantTemplates variant={variant} />
            </div>
          ))}
        </div>
      ) : (
        <p className="text-xs text-slate-500 dark:text-slate-400">{t("variantsEmpty")}</p>
      )}
      <button
        type="button"
        className={secondaryButtonClass}
        onClick={() => setShowForm((visible) => !visible)}
      >
        {showForm ? t("commonCancel") : t("variantsAdd")}
      </button>
      {showForm ? (
        <div className="space-y-2">
          <input
            className={inputClass}
            value={color}
            onChange={(event) => setColor(event.target.value)}
            placeholder={t("variantsColor")}
            aria-label={t("variantsColor")}
            required
          />
          <div className="grid grid-cols-2 gap-2">
            <input
              className={inputClass}
              value={sku}
              onChange={(event) => setSku(event.target.value)}
              placeholder={t("productsSku")}
              aria-label={t("productsSku")}
            />
            <input
              className={inputClass}
              value={barcode}
              onChange={(event) => setBarcode(event.target.value)}
              placeholder={t("productsBarcode")}
              aria-label={t("productsBarcode")}
            />
          </div>
          <button
            type="button"
            className={primaryButtonClass}
            onClick={() => createMutation.mutate()}
            disabled={createMutation.isPending || !color.trim()}
          >
            {createMutation.isPending ? t("commonSaving") : t("variantsCreate")}
          </button>
          {createMutation.isError ? (
            <p className={errorBannerClass}>{errorText(createMutation.error)}</p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

function ProductForm({
  categories,
  isPending,
  error,
  onCancel,
  onSubmit,
}: {
  categories: Category[];
  isPending: boolean;
  error: string | null;
  onCancel: () => void;
  onSubmit: (payload: ProductPayload) => void;
}) {
  const [name, setName] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [sku, setSku] = useState("");
  const [barcode, setBarcode] = useState("");
  const [costPrice, setCostPrice] = useState("0");
  const [retailPrice, setRetailPrice] = useState("0");
  const [wholesalePrice, setWholesalePrice] = useState("0");
  const [minStock, setMinStock] = useState("5");
  const [packSize, setPackSize] = useState("6");
  const [initialPacks, setInitialPacks] = useState("0");
  const [formError, setFormError] = useState<string | null>(null);

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const cleanInitialPacks = initialPacks.trim() || "0";
    if (
      !/^\d+$/.test(cleanInitialPacks) ||
      !Number.isSafeInteger(Number(cleanInitialPacks))
    ) {
      setFormError(t("productsErrInitialPacks"));
      return;
    }
    const cleanPackSize = packSize.trim();
    const parsedPackSize = Number(cleanPackSize);
    if (
      !/^[1-9]\d*$/.test(cleanPackSize) ||
      !Number.isSafeInteger(parsedPackSize)
    ) {
      setFormError(t("productsErrPackSize"));
      return;
    }
    const cleanMinStock = minStock.trim() || "0";
    if (!/^\d+$/.test(cleanMinStock) || !Number.isSafeInteger(Number(cleanMinStock))) {
      setFormError(t("productsErrMinStock"));
      return;
    }
    setFormError(null);
    onSubmit({
      name: name.trim(),
      category_id: categoryId || null,
      sku: sku.trim(),
      barcode: barcode.trim(),
      cost_price: costPrice.trim() || "0",
      retail_price: retailPrice.trim() || "0",
      wholesale_price: wholesalePrice.trim() || "0",
      min_stock: cleanMinStock,
      pack_size: parsedPackSize,
      initial_quantity: cleanInitialPacks,
    });
  };

  return (
    <form className={`${cardClass} space-y-3`} onSubmit={handleSubmit} noValidate>
      <h2 className={labelClass}>{t("productsAdd")}</h2>
      <div>
        <label className={labelClass} htmlFor="product-name">
          {t("productsName")}
        </label>
        <input
          id="product-name"
          className={inputClass}
          value={name}
          onChange={(event) => setName(event.target.value)}
          placeholder={t("productsNamePlaceholder")}
          required
        />
      </div>

      <div>
        <label className={labelClass} htmlFor="product-category">
          {t("productsCategory")}
        </label>
        <select
          id="product-category"
          className={selectClass}
          value={categoryId}
          onChange={(event) => setCategoryId(event.target.value)}
        >
          <option value="">{t("productsCategoryNone")}</option>
          {categories.map((category) => (
            <option key={category.id} value={category.id}>
              {category.name}
            </option>
          ))}
        </select>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className={labelClass} htmlFor="product-cost">
            {t("productsCostPrice")}
          </label>
          <NumericInput
            id="product-cost"
            className={inputClass}
            value={costPrice}
            onValueChange={setCostPrice}
            kind="decimal"
            inputMode="decimal"
          />
        </div>
        <div>
          <label className={labelClass} htmlFor="product-retail">
            {t("productsRetailPrice")}
          </label>
          <NumericInput
            id="product-retail"
            className={inputClass}
            value={retailPrice}
            onValueChange={setRetailPrice}
            kind="decimal"
            inputMode="decimal"
          />
        </div>
      </div>

      <div>
        <label className={labelClass} htmlFor="product-initial-quantity">
          {t("productsInitialPacks")}
        </label>
        <NumericInput
          id="product-initial-quantity"
          className={inputClass}
          value={initialPacks}
          onValueChange={(value) => {
            setInitialPacks(value);
            setFormError(null);
          }}
          required
        />
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{t("productsInitialPacksHint")}</p>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className={labelClass} htmlFor="product-pack-size">
            {t("productsPackSize")}
          </label>
          <NumericInput
            id="product-pack-size"
            className={inputClass}
            value={packSize}
            onValueChange={(value) => {
              setPackSize(value);
              setFormError(null);
            }}
            required
          />
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{t("productsPackSizeHint")}</p>
        </div>
        <div>
          <label className={labelClass} htmlFor="product-min-stock">
            {t("productsMinStock")}
          </label>
          <NumericInput
            id="product-min-stock"
            className={inputClass}
            value={minStock}
            onValueChange={(value) => {
              setMinStock(value);
              setFormError(null);
            }}
            required
          />
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {formatQuantity(minStock.trim() || "0")} {t("unitPack")}
          </p>
        </div>
      </div>

      <details className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/60 px-3 py-2">
        <summary className="tap-target cursor-pointer select-none py-2 text-xs font-medium text-slate-600 dark:text-slate-300">
          {t("productsMore")}
        </summary>
        <div className="space-y-3 pt-1">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelClass} htmlFor="product-sku">
                {t("productsSku")}
              </label>
              <input
                id="product-sku"
                className={inputClass}
                value={sku}
                onChange={(event) => setSku(event.target.value)}
              />
            </div>
            <div>
              <label className={labelClass} htmlFor="product-barcode">
                {t("productsBarcode")}
              </label>
              <input
                id="product-barcode"
                className={inputClass}
                value={barcode}
                onChange={(event) => setBarcode(event.target.value)}
                inputMode="numeric"
              />
            </div>
          </div>

          <div>
            <label className={labelClass} htmlFor="product-wholesale">
              {t("productsWholesalePrice")}
            </label>
            <NumericInput
              id="product-wholesale"
              className={inputClass}
              value={wholesalePrice}
              onValueChange={setWholesalePrice}
              kind="decimal"
              inputMode="decimal"
            />
          </div>
        </div>
      </details>

      {formError || error ? <p className={errorBannerClass}>{formError ?? error}</p> : null}

      <div className="flex gap-2">
        <button
          type="submit"
          className={primaryButtonClass}
          disabled={isPending}
        >
          {isPending ? t("commonSaving") : t("productsCreateSubmit")}
        </button>
        <button
          type="button"
          className={secondaryButtonClass}
          onClick={onCancel}
          disabled={isPending}
        >
          {t("commonCancel")}
        </button>
      </div>
    </form>
  );
}

function ProductCard({ product }: { product: Product }) {
  const queryClient = useQueryClient();
  const [showTiers, setShowTiers] = useState(false);
  const [showVariants, setShowVariants] = useState(false);
  const [tierQty, setTierQty] = useState("2");
  const [tierPrice, setTierPrice] = useState("");

  const invalidateProducts = () => queryClient.invalidateQueries({ queryKey: ["products"] });

  const archiveMutation = useMutation({
    mutationFn: () =>
      product.is_archived
        ? unarchiveProduct(requireAccessToken(), product.id)
        : archiveProduct(requireAccessToken(), product.id),
    onSuccess: () => {
      void invalidateProducts();
      void queryClient.invalidateQueries({ queryKey: ["stock"] });
      void queryClient.invalidateQueries({ queryKey: ["low-stock"] });
    },
  });

  const imageMutation = useMutation({
    mutationFn: (file: File) => uploadProductImage(requireAccessToken(), product.id, file),
    onSuccess: () => void invalidateProducts(),
  });

  const tierMutation = useMutation({
    mutationFn: () =>
      addPriceTier(requireAccessToken(), product.id, {
        min_quantity: Number(tierQty),
        price: tierPrice.trim(),
      }),
    onSuccess: () => {
      setTierPrice("");
      void invalidateProducts();
    },
  });

  const deleteTierMutation = useMutation({
    mutationFn: (tierId: string) => deletePriceTier(requireAccessToken(), product.id, tierId),
    onSuccess: () => void invalidateProducts(),
  });

  const tiers = [...product.price_tiers].sort((a, b) => a.min_quantity - b.min_quantity);

  return (
    <article className={cardClass}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="truncate text-sm font-semibold text-slate-900 dark:text-slate-50">{product.name}</h3>
            {product.is_archived ? (
              <span className={pillClass}>{t("productsArchivedBadge")}</span>
            ) : null}
          </div>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            {product.category?.name ?? t("productsCategoryNone")} · {t("productsPackSize")}:{" "}
            {product.pack_size}
            {product.sku ? ` · ${product.sku}` : ""}
            {product.barcode ? ` · ${product.barcode}` : ""}
          </p>
        </div>
        {product.image ? (
          <img
            src={product.image}
            alt={product.name}
            className="h-12 w-12 shrink-0 rounded-xl border border-slate-200 dark:border-slate-800 object-cover"
          />
        ) : null}
      </div>

      <dl className="mt-3 grid grid-cols-3 gap-2 text-xs">
        <div>
          <dt className="text-slate-500 dark:text-slate-400">{t("productsCostPrice")}</dt>
          <dd className="mt-0.5 font-medium text-slate-700 dark:text-slate-200">
            {formatUzs(product.cost_price)}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500 dark:text-slate-400">{t("productsRetailPrice")}</dt>
          <dd className="mt-0.5 font-semibold text-slate-900 dark:text-slate-50">
            {formatUzs(product.retail_price)}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500 dark:text-slate-400">{t("productsStockLabel")}</dt>
          <dd className="mt-0.5 font-semibold text-slate-900 dark:text-slate-50">
            {formatQuantity(product.stock_quantity)} {t("unitPack")}
          </dd>
        </div>
      </dl>

      <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
        {t("productsWholesalePrice")}: {formatUzs(product.wholesale_price)} ·{" "}
        {t("productsMinStock")}: {formatQuantity(product.min_stock)} {t("unitPack")}
      </p>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          className={secondaryButtonClass}
          onClick={() => archiveMutation.mutate()}
          disabled={archiveMutation.isPending}
        >
          {product.is_archived ? t("productsUnarchive") : t("productsArchive")}
        </button>
        <label className={`${secondaryButtonClass} inline-flex cursor-pointer items-center`}>
          {imageMutation.isPending ? t("productsImageUploading") : t("productsImageUpload")}
          <input
            type="file"
            accept="image/*"
            className="sr-only"
            disabled={imageMutation.isPending}
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) imageMutation.mutate(file);
              event.target.value = "";
            }}
          />
        </label>
        <button
          type="button"
          className={secondaryButtonClass}
          onClick={() => setShowTiers((value) => !value)}
        >
          {t("productsTiers")}
          {tiers.length > 0 ? ` (${tiers.length})` : ""}
        </button>
        <button
          type="button"
          className={secondaryButtonClass}
          onClick={() => setShowVariants((value) => !value)}
        >
          {t("variantsTitle")}
        </button>
      </div>

      {archiveMutation.isError ? (
        <p className={`${errorBannerClass} mt-2`}>{errorText(archiveMutation.error)}</p>
      ) : null}
      {imageMutation.isError ? (
        <p className={`${errorBannerClass} mt-2`}>{errorText(imageMutation.error)}</p>
      ) : null}

      {showTiers ? (
        <div className="mt-3 space-y-2 rounded-xl bg-slate-50 dark:bg-slate-900/60 p-3">
          {tiers.length === 0 ? (
            <p className="text-xs text-slate-500 dark:text-slate-400">{t("productsTiersEmpty")}</p>
          ) : (
            <ul className="space-y-1">
              {tiers.map((tier) => (
                <li
                  key={tier.id}
                  className="flex items-center justify-between gap-2 text-xs text-slate-700 dark:text-slate-200"
                >
                  <span>
                    {tier.min_quantity}+ {t("unitPack")} — {formatUzs(tier.price)}
                  </span>
                  <button
                    type="button"
                    className={dangerButtonClass}
                    onClick={() => deleteTierMutation.mutate(tier.id)}
                    disabled={deleteTierMutation.isPending}
                  >
                    {t("commonDelete")}
                  </button>
                </li>
              ))}
            </ul>
          )}

          <div className="flex items-end gap-2">
            <div className="w-24">
              <label className={labelClass} htmlFor={`tier-qty-${product.id}`}>
                {t("productsTierMinQty")}
              </label>
              <NumericInput
                id={`tier-qty-${product.id}`}
                className={inputClass}
                value={tierQty}
                onValueChange={setTierQty}
              />
            </div>
            <div className="flex-1">
              <label className={labelClass} htmlFor={`tier-price-${product.id}`}>
                {t("productsTierPrice")}
              </label>
              <NumericInput
                id={`tier-price-${product.id}`}
                className={inputClass}
                value={tierPrice}
                onValueChange={setTierPrice}
                kind="decimal"
                inputMode="decimal"
              />
            </div>
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={() => tierMutation.mutate()}
              disabled={tierMutation.isPending || !tierPrice.trim()}
            >
              {t("commonAdd")}
            </button>
          </div>
          {tierMutation.isError ? (
            <p className={errorBannerClass}>{errorText(tierMutation.error)}</p>
          ) : null}
          {showVariants ? <ProductVariants product={product} /> : null}
          {deleteTierMutation.isError ? (
            <p className={errorBannerClass}>{errorText(deleteTierMutation.error)}</p>
          ) : null}
        </div>
      ) : null}
    </article>
  );
}

export function ProductsPage() {
  const queryClient = useQueryClient();
  const [showForm, setShowForm] = useState(false);
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const [showArchived, setShowArchived] = useState(false);
  const [categoryName, setCategoryName] = useState("");

  const categoriesQuery = useQuery({
    queryKey: ["categories"],
    queryFn: () => listCategories(requireAccessToken()),
  });
  const productsQuery = useQuery({
    queryKey: ["products", deferredSearch.trim(), showArchived],
    queryFn: ({ signal }) =>
      listProducts(
        requireAccessToken(),
        {
          q: deferredSearch.trim() || undefined,
          include_archived: showArchived,
          limit: 100,
        },
        signal,
      ),
  });

  const createProductMutation = useMutation({
    mutationFn: (payload: ProductPayload) => createProduct(requireAccessToken(), payload),
    onSuccess: () => {
      setShowForm(false);
      void queryClient.invalidateQueries({ queryKey: ["products"] });
      void queryClient.invalidateQueries({ queryKey: ["stock"] });
      void queryClient.invalidateQueries({ queryKey: ["low-stock"] });
      void queryClient.invalidateQueries({ queryKey: ["movements"] });
    },
  });

  const createCategoryMutation = useMutation({
    mutationFn: () => createCategory(requireAccessToken(), categoryName.trim()),
    onSuccess: () => {
      setCategoryName("");
      void queryClient.invalidateQueries({ queryKey: ["categories"] });
    },
  });

  const products = productsQuery.data?.items ?? [];
  const categories = categoriesQuery.data ?? [];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h1 className={pageTitleClass}>{t("productsTitle")}</h1>
        <button
          type="button"
          className={`${secondaryButtonClass} shrink-0`}
          onClick={() => setShowForm((value) => !value)}
        >
          {showForm ? t("commonCancel") : t("productsAdd")}
        </button>
      </div>

      {showForm ? (
        <ProductForm
          categories={categories}
          isPending={createProductMutation.isPending}
          error={
            createProductMutation.isError ? errorText(createProductMutation.error) : null
          }
          onCancel={() => setShowForm(false)}
          onSubmit={(payload) => createProductMutation.mutate(payload)}
        />
      ) : null}

      <section className={`${cardClass} space-y-2`}>
        <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400 dark:text-slate-400">
          {t("productsCategoriesTitle")}
        </h2>
        <div className="flex flex-wrap gap-1.5">
          {categories.length === 0 ? (
            <span className="text-xs text-slate-500 dark:text-slate-400">{t("commonEmpty")}</span>
          ) : (
            categories.map((category) => (
              <span key={category.id} className={pillClass}>
                {category.name}
              </span>
            ))
          )}
        </div>
        <div className="flex gap-2">
          <input
            className={inputClass}
            value={categoryName}
            onChange={(event) => setCategoryName(event.target.value)}
            placeholder={t("productsCategoryNamePlaceholder")}
            aria-label={t("productsCategoryNamePlaceholder")}
          />
          <button
            type="button"
            className={`${secondaryButtonClass} shrink-0`}
            onClick={() => createCategoryMutation.mutate()}
            disabled={createCategoryMutation.isPending || !categoryName.trim()}
          >
            {t("productsAddCategory")}
          </button>
        </div>
        {createCategoryMutation.isError ? (
          <p className={errorBannerClass}>{errorText(createCategoryMutation.error)}</p>
        ) : null}
      </section>

      <div className="space-y-2">
        <input
          type="search"
          className={inputClass}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder={t("productsSearchPlaceholder")}
          aria-label={t("productsSearchPlaceholder")}
        />
        <label className="tap-target flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
          <input
            type="checkbox"
            checked={showArchived}
            onChange={(event) => setShowArchived(event.target.checked)}
          />
          {t("productsShowArchived")}
        </label>
      </div>

      {productsQuery.isPending ? (
        <p className="py-6 text-center text-sm text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
      ) : productsQuery.isError ? (
        <div className={`${errorBannerClass} space-y-2`}>
          <p>{errorText(productsQuery.error)}</p>
          <button
            type="button"
            className={secondaryButtonClass}
            onClick={() => void productsQuery.refetch()}
          >
            {t("retry")}
          </button>
        </div>
      ) : products.length === 0 ? (
        <section className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 p-8 text-center">
          <p className="text-sm font-medium text-slate-900 dark:text-slate-50">{t("productsEmpty")}</p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{t("productsEmptyHint")}</p>
        </section>
      ) : (
        <div className="space-y-3">
          {products.map((product) => (
            <ProductCard key={product.id} product={product} />
          ))}
        </div>
      )}
    </div>
  );
}
