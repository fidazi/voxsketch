import type { FacialAttributes } from "../types/workflow";

type FieldSpec = { path: string; options?: string[] };
const colors = ["black", "brown", "blonde", "gray", "white", "red", "other"];
const size = ["small", "medium", "large"];
const groups: { title: string; fields: FieldSpec[] }[] = [
  { title: "General", fields: [
    { path: "age_group", options: ["child", "teen", "young_adult", "middle_aged", "older_adult"] },
    { path: "gender", options: ["male", "female", "nonbinary", "other"] },
    { path: "face_shape", options: ["oval", "round", "square", "rectangular", "heart", "diamond"] },
    { path: "skin_tone", options: ["very_light", "light", "medium", "olive", "brown", "dark", "very_dark"] },
  ] },
  { title: "Hair", fields: [{ path: "hair.length", options: ["bald", "very_short", "short", "medium", "long"] }, { path: "hair.style" }, { path: "hair.color", options: colors }, { path: "hair.texture" }] },
  { title: "Eyes", fields: [{ path: "eyes.size", options: size }, { path: "eyes.shape" }, { path: "eyes.color", options: ["brown", "black", "blue", "green", "gray", "hazel", "other"] }] },
  { title: "Eyebrows", fields: [{ path: "eyebrows.thickness", options: ["thin", "medium", "thick"] }, { path: "eyebrows.shape" }] },
  { title: "Nose", fields: [{ path: "nose.size", options: size }, { path: "nose.width", options: ["narrow", "medium", "broad"] }, { path: "nose.shape" }] },
  { title: "Lips", fields: [{ path: "lips.size", options: ["thin", "medium", "full"] }, { path: "lips.shape" }] },
  { title: "Facial Hair", fields: [{ path: "facial_hair.type", options: ["none", "beard", "short_beard", "mustache", "goatee", "stubble"] }, { path: "facial_hair.color", options: colors }] },
];
export const readable = (value: string) => value.replaceAll("_", " ");
function valueAt(attributes: FacialAttributes, path: string): string {
  const [group, field] = path.split(".");
  const value = attributes[group as keyof FacialAttributes];
  return (field ? (value as Record<string, string | null>)[field] : value as string | null) ?? "";
}

export function AttributeForm({ value, onChange, disabled = false }: { value: FacialAttributes; onChange: (value: FacialAttributes) => void; disabled?: boolean }) {
  function update(path: string, text: string) {
    const [group, field] = path.split(".");
    const next = structuredClone(value);
    if (field) (next[group as keyof FacialAttributes] as Record<string, string | null>)[field] = text || null;
    else Object.assign(next, { [group]: text || null });
    onChange(next);
  }
  return <div className="attribute-form">
    {groups.map(group => <fieldset key={group.title} disabled={disabled}><legend>{group.title}</legend><div className="field-grid">
      {group.fields.map(field => <label key={field.path} htmlFor={field.path}>{readable(field.path.split(".").at(-1)!)}
        {field.options ? <select id={field.path} value={valueAt(value, field.path)} onChange={event => update(field.path, event.target.value)}>
          <option value="">Unknown / not described</option>{field.options.map(option => <option key={option} value={option}>{readable(option)}</option>)}
        </select> : <input id={field.path} maxLength={200} placeholder="Not described" value={valueAt(value, field.path)} onChange={event => update(field.path, event.target.value)} />}
      </label>)}
    </div></fieldset>)}
    {(["accessories", "visible_marks", "free_text_notes"] as const).map(key => <label key={key}>{readable(key)} (one per line)
      <textarea disabled={disabled} rows={3} maxLength={4000} value={value[key].join("\n")} onChange={event => onChange({ ...value, [key]: event.target.value ? event.target.value.split("\n") : [] })} />
    </label>)}
  </div>;
}

export function AttributeSummary({ attributes }: { attributes: FacialAttributes }) {
  const rows: [string, string][] = [];
  for (const [key, value] of Object.entries(attributes)) {
    if (Array.isArray(value)) { if (value.length) rows.push([readable(key), value.join(", ")]); }
    else if (value && typeof value === "object") {
      const details = Object.entries(value).filter(([, item]) => item).map(([field, item]) => `${readable(field)}: ${readable(String(item))}`);
      if (details.length) rows.push([readable(key), details.join(", ")]);
    } else if (value) rows.push([readable(key), readable(value)]);
  }
  return <dl className="attribute-summary">{rows.map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>;
}
