package main.newsmap.web;

import java.util.regex.Pattern;
import main.newsmap.web.dto.EventFeedDTO.EventDTO;

record FollowArea(int km, double lat, double lon) {
    private static final Pattern FORMAT = Pattern.compile(
            "(25|100|250) km @ (-?[0-9]{1,2}[.][0-9]{4}),(-?[0-9]{1,3}[.][0-9]{4})");

    static FollowArea parse(String value) {
        var match = FORMAT.matcher(value);
        if (!match.matches()) throw new IllegalArgumentException("Invalid follow area");
        double lat = Double.parseDouble(match.group(2)), lon = Double.parseDouble(match.group(3));
        if (!valid(lat, lon)) throw new IllegalArgumentException("Invalid area center");
        return new FollowArea(Integer.parseInt(match.group(1)), lat, lon);
    }

    private static boolean valid(double lat, double lon) {
        return Math.abs(lat) <= 90 && Math.abs(lon) <= 180 && (lat != 0 || lon != 0);
    }

    boolean contains(EventDTO event) {
        if (event.lat() == null || event.lon() == null || !valid(event.lat(), event.lon())
                || "unresolved".equals(event.locationMethod()) || "COUNTRY".equals(event.locationScope())
                || "GLOBAL".equals(event.locationScope())) return false;
        double a = Math.sin(Math.toRadians(event.lat()-lat)/2);
        double b = Math.sin(Math.toRadians(event.lon()-lon)/2);
        double h = a*a + Math.cos(Math.toRadians(lat))*Math.cos(Math.toRadians(event.lat()))*b*b;
        return 12742 * Math.asin(Math.sqrt(Math.min(1,h))) <= km;
    }
}
