package analysis.enrichment;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.text.Normalizer;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.zip.ZipFile;

/** Geographic coordinates come from bundled records or the local GeoNames catalog. */
public final class PlaceCatalog {
    public record Place(String name, double lat, double lon, String scope) {}
    private record City(String name, double lat, double lon) {}
    private static final Path CITY_ARCHIVE = Path.of("data/geonames-cities500.zip");
    private final Map<String,Place> countries = new HashMap<>();
    private final Map<String,Place> cities = new HashMap<>();
    public PlaceCatalog() throws Exception {
        try (var input = PlaceCatalog.class.getResourceAsStream("/world.json")) {
            if (input == null) throw new IllegalStateException("Country gazetteer unavailable");
            for (var feature : new ObjectMapper().readTree(input).path("features")) {
                var p = feature.path("properties");
                if (!p.path("label_x").isNumber() || !p.path("label_y").isNumber()) continue;
                var place = new Place(p.path("name_long").asText(),p.path("label_y").asDouble(),p.path("label_x").asDouble(),"COUNTRY");
                for (String field : new String[]{"iso_a2","iso_a2_eh","iso_a3","iso_a3_eh","adm0_a3","name","name_long"}) {
                    String value=p.path(field).asText();
                    if (!value.isBlank() && !value.equals("-99")) countries.put(normalize(value),place);
                }
            }
        }
        city("Abuja","NG",9.0579,7.4951);
        city("Paris","FR",48.8566,2.3522); city("London","GB",51.5074,-0.1278);
        city("Berlin","DE",52.5200,13.4050); city("Kyiv","UA",50.4501,30.5234);
        city("Moscow","RU",55.7558,37.6173); city("Tehran","IR",35.6892,51.3890);
        city("Tokyo","JP",35.6762,139.6503); city("New Delhi","IN",28.6139,77.2090);
        city("Bangkok","TH",13.7563,100.5018); city("Doha","QA",25.2854,51.5310);
        city("Barcelona","ES",41.3874,2.1686); city("Madrid","ES",40.4168,-3.7038);
        city("Valencia","ES",39.4699,-0.3763); city("San Francisco","US",37.7749,-122.4194);
        city("Washington DC","US",38.8951,-77.0364); city("New York","US",40.7128,-74.0060);
    }
    static String normalize(String text) {
        return Normalizer.normalize(text.trim().toLowerCase(Locale.ROOT), Normalizer.Form.NFD)
                .replaceAll("\\p{M}+", "").replace('ı', 'i');
    }
    private void city(String name,String code,double lat,double lon) {
        var country=countries.get(normalize(code));
        if (country!=null) cities.put(normalize(name)+":"+normalize(code),new Place(name+", "+country.name(),lat,lon,"CITY"));
    }
    public Place lookup(String name,String code,String scope) {
        if (!scope.equals("CITY") && !scope.equals("COUNTRY")) return null;
        String countryCode = normalize(code);
        var country = countries.get(countryCode);
        if (country == null || scope.equals("COUNTRY")) return country;

        String cityKey = normalize(name) + ":" + countryCode;
        var match = DownloadedCities.INDEX.get(cityKey);
        if (match == null) return cities.getOrDefault(cityKey, country);
        if (match.isEmpty()) return country;

        City city = match.get();
        return new Place(city.name() + ", " + country.name(), city.lat(), city.lon(), "CITY");
    }

    private static final class DownloadedCities {
        private static final Map<String, Optional<City>> INDEX = load();

        private static Map<String, Optional<City>> load() {
            if (!Files.isRegularFile(CITY_ARCHIVE)) return Map.of();
            Map<String, Optional<City>> index = new HashMap<>();
            try (ZipFile archive = new ZipFile(CITY_ARCHIVE.toFile())) {
                var entry = archive.getEntry("cities500.txt");
                if (entry == null) throw new IOException("City table missing");
                try (var reader = new BufferedReader(new InputStreamReader(archive.getInputStream(entry), StandardCharsets.UTF_8))) {
                    String line;
                    while ((line = reader.readLine()) != null) {
                        String[] row = line.split("\t", 10);
                        if (row.length < 9 || !row[6].equals("P")) continue;
                        City city = new City(row[1], Double.parseDouble(row[4]), Double.parseDouble(row[5]));
                        String country = normalize(row[8]);
                        register(index, row[1], country, city);
                        register(index, row[2], country, city);
                    }
                }
            } catch (IOException | NumberFormatException error) {
                System.err.println("[Geocoding] Could not load the GeoNames city catalog.");
                return Map.of();
            }
            return index;
        }

        private static void register(Map<String, Optional<City>> index, String name, String country, City city) {
            if (!name.isBlank()) index.merge(normalize(name) + ":" + country, Optional.of(city),
                    (existing, incoming) -> existing.equals(incoming) ? existing : Optional.empty());
        }
    }
}
