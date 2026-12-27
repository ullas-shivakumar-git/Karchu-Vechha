// One chart for all the foods. chart is { title, foods: [{ name, size }], bars, rest, table }.
// A bar is one nutrient: { label, text, unit, amount, parts, parts_text }, with one part for each food.
export default function NutritionChart({ chart }) {
  const { title, foods, bars, rest, table } = chart
  const many = foods.length > 1

  // Only bars in the same unit can share a scale. Calories are not grams, so they fill their own bar.
  const most = (unit) => Math.max(...bars.filter((bar) => bar.unit === unit).map((bar) => bar.amount), 0.01)

  return (
    <figure className="chart">
      <figcaption>{title}</figcaption>
      <ul className="foods">
        {foods.map((food, i) => (
          <li key={food.name}>
            <span className={`dot food-${i + 1}`} aria-hidden="true" />
            <span><strong>{food.name}</strong> {food.size}</span>
          </li>
        ))}
      </ul>
      {table ? (
        <div className="wide">
          <table>
            <thead>
              <tr>
                <th scope="col">Nutrient</th>
                {many && foods.map((food) => <th scope="col" key={food.name}>{food.name}</th>)}
                <th scope="col">Total</th>
              </tr>
            </thead>
            <tbody>
              {bars.map((bar) => (
                <tr key={bar.label}>
                  <th scope="row">{bar.label}</th>
                  {many && bar.parts_text.map((text, i) => <td key={foods[i].name}>{text}</td>)}
                  <td><strong>{bar.text}</strong></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <ul className="parts">
          {bars.map((bar) => (
            <li key={bar.label}>
              <span>{bar.label}</span>
              <strong>{bar.text}</strong>
              <span className="stack" aria-hidden="true">
                {bar.parts.map((part, i) => part > 0 && (
                  <span key={foods[i].name} className={`food-${i + 1}`} style={{ width: `${(part / most(bar.unit)) * 100}%` }} />
                ))}
              </span>
              {many && (
                <small className="soft">{foods.map((food, i) => `${food.name} ${bar.parts_text[i]}`).join(' · ')}</small>
              )}
            </li>
          ))}
        </ul>
      )}
      <p className="soft">{rest}</p>
    </figure>
  )
}
