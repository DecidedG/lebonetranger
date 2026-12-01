"""Matching routes that have layovers.

Two different rules, on purpose:

- Parcels: only the real departure and arrival count. A traveller who only
  changes planes somewhere stays airside and cannot pick up or hand over a
  parcel there.
- Accompaniment: any leg in common counts (when the family accepts help on
  part of the journey), because the connection is where help matters most.
"""

from .airports import airport_search_term


def _matches(point, term):
    """Same rule as the listing filters: the searched city appears in the airport."""
    return airport_search_term(term).casefold() in (point or "").casefold()


def covers(points, origin="", destination="", whole_route=True):
    """Does a route (airports in flying order) fit a search from origin to destination?

    whole_route=True : origin must be the departure and destination the arrival.
    whole_route=False: any part of the route will do (origin before destination).
    Either end of the search may be left empty.
    """
    origin = (origin or "").strip()
    destination = (destination or "").strip()
    if not (origin or destination):
        return True
    if not points:
        return False

    last = len(points) - 1
    if whole_route:
        return ((not origin or _matches(points[0], origin))
                and (not destination or (last > 0 and _matches(points[last], destination))))

    starts = [i for i in range(last) if _matches(points[i], origin)] if origin else None
    ends = [j for j in range(1, last + 1) if _matches(points[j], destination)] if destination else None
    if starts is None:
        return bool(ends)
    if ends is None:
        return bool(starts)
    return any(i < j for i in starts for j in ends)


def trip_fits_search(trip, origin, destination):
    """Travellers page: the whole trip, or any part of it when the traveller can accompany someone."""
    return (covers(trip.route_points, origin, destination, whole_route=True)
            or (trip.elder and covers(trip.route_points, origin, destination, whole_route=False)))


def accompaniment_fits_search(req, origin, destination):
    """Requests page: any part of the journey, unless the family needs the whole journey covered."""
    return covers(req.route_points, origin, destination, whole_route=not req.partial_ok)
