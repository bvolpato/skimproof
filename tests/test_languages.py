"""One small project for each language. A line of `want` is a call: -> is proved, ~ only fits by name, and nothing means that it is not ours."""

import re
from pathlib import Path

import pytest

from skimproof import repo, syntax

pytest.importorskip("tree_sitter")

LANGUAGES = {
    "c": ({
        "main.c": """\
#include <stdio.h>
#include "store.h"
static int helper(int n) { return n + 1; }
int main(void) { store_t s; store_save(&s, 1); helper(2); CHECK(1); printf("x"); s.go(1); return 0; }
""",
        "store.c": """\
#include "store.h"
static int helper(int n) { return n; }
int store_save(store_t *s, int n) { return helper(n); }
""",
        "store.h": """\
typedef struct store { int n; } store_t;
int store_save(store_t *s, int n);
#define CHECK(x) ((x) ? 0 : 1)
""",
    }, """
main.c:4 CHECK -> store.h:3 CHECK
main.c:4 go
main.c:4 helper -> main.c:3 helper
main.c:4 printf
main.c:4 store_save -> store.c:3 store_save
"""),
    "c++": ({
        "include/store.h": """\
#pragma once
#include <string>
namespace app {
class Store { public: Store(int n); int save(const std::string &p, int n); int save(int n); void flush(); virtual void spin(); static int make(int n); private: int n_; };
int top_level(int x);
inline int tiny(int x) { return x + 1; }
#define CHECK(x) do { if (!(x)) abort(); } while (0)
}
""",
        "src/main.cpp": """\
#include "store.h"
#include <memory>
class Other { public: void flush() {} };
static int helper(int x) { return x * 2; }
int main() {
  app::Store s(1);
  s.save("a", 2);
  s.save(2);
  s.spin();
  auto p = std::make_unique<app::Store>(1);
  p->flush();
  app::Store::make(3);
  app::top_level(4);
  helper(5);
  CHECK(s.save(1));
  std::flush(1);
  unknown->flush();
  Other o; o.flush();
  return 0;
}
""",
        "src/other.cpp": """\
int top_level(int x);
int use() { return top_level(1); }
""",
        "src/store.cpp": """\
#include "store.h"
namespace app {
static int helper(int x) { return x; }
Store::Store(int n) : n_(n) {}
int Store::save(const std::string &p, int n) { return helper(n); }
int Store::save(int n) { flush(); return save("x", n); }
void Store::flush() { tiny(1); }
void Store::spin() {}
int Store::make(int n) { return n; }
int top_level(int x) { return helper(x); }
}
""",
    }, """
src/main.cpp:7 save -> src/store.cpp:5 Store.save
src/main.cpp:8 save -> src/store.cpp:6 Store.save
src/main.cpp:9 spin ~ src/store.cpp:8 Store.spin
src/main.cpp:10 make_unique
src/main.cpp:11 flush -> src/store.cpp:7 Store.flush
src/main.cpp:12 make -> src/store.cpp:9 Store.make
src/main.cpp:13 top_level -> src/store.cpp:10 top_level
src/main.cpp:14 helper -> src/main.cpp:4 helper
src/main.cpp:15 CHECK -> include/store.h:7 CHECK
src/main.cpp:15 save -> src/store.cpp:6 Store.save
src/main.cpp:16 flush
src/main.cpp:17 flush
src/main.cpp:18 flush -> src/main.cpp:3 Other.flush
src/store.cpp:5 helper -> src/store.cpp:3 helper
src/store.cpp:6 flush -> src/store.cpp:7 Store.flush
src/store.cpp:6 save -> src/store.cpp:5 Store.save
src/store.cpp:7 tiny -> include/store.h:6 tiny
src/store.cpp:10 helper -> src/store.cpp:3 helper
src/other.cpp:2 top_level
"""),
    "c#": ({
        "Api.cs": """\
using App.Data;
namespace App.Web;
public interface IStore { void Keep(int x); }
public class Api {
  private readonly Store _store;
  public Api(Store store) { _store = store; }
  public void Run(IStore i, Cache c) {
    _store.Save(1);
    _store.Save(1, 2);
    Helper(1);
    this.Helper(2);
    var s = new Store();
    s.Spin();
    Store.Open();
    i.Keep(1);
    c.Put();
  }
  static void Helper(int x) {}
}
""",
        "Store.cs": """\
namespace App.Data {
  public class Store { public void Save(int x) {} public void Save(int x, int y) {} public virtual void Spin() {} public static Store Open() { return new Store(); } }
}
namespace Lib { public class Cache { public void Put() {} } }
""",
    }, """
Api.cs:8 Save -> Store.cs:2 Store.Save
Api.cs:9 Save -> Store.cs:2 Store.Save
Api.cs:10 Helper -> Api.cs:18 Api.Helper
Api.cs:11 Helper -> Api.cs:18 Api.Helper
Api.cs:12 Store -> Store.cs:2 Store
Api.cs:13 Spin ~ Store.cs:2 Store.Spin
Api.cs:14 Open -> Store.cs:2 Store.Open
Api.cs:15 Keep ~ Api.cs:3 IStore.Keep
Api.cs:16 Put
"""),
    "kotlin": ({
        "Api.kt": """\
package app.web
import app.data.Store
import app.data.topLevel
class Api(private val store: Store) {
  fun run(b: app.data.Base, r: Redis) {
    store.save(1)
    helper(1)
    val s = Store()
    s.save(2)
    topLevel(3)
    b.spin()
    r.save(1)
    Util.make(1)
  }
  private fun helper(x: Int) {}
}
object Util { fun make(n: Int) {} }
""",
        "Store.kt": """\
package app.data

class Store {
  fun save(x: Int) {}
}

open class Base {
  open fun spin() {}
}

fun topLevel(x: Int) {}
""",
    }, """
Api.kt:6 save -> Store.kt:4 Store.save
Api.kt:7 helper -> Api.kt:15 Api.helper
Api.kt:8 Store -> Store.kt:3 Store
Api.kt:9 save -> Store.kt:4 Store.save
Api.kt:10 topLevel -> Store.kt:11 topLevel
Api.kt:11 spin ~ Store.kt:8 Base.spin
Api.kt:12 save
Api.kt:13 make -> Api.kt:17 Util.make
"""),
    "scala": ({
        "Api.scala": """\
package app.web
import app.data.{Store, Keeper, Tools}
class Api(store: Store) {
  def run(k: Keeper): Unit = {
    store.save(1)
    helper(1)
    val s = new Store()
    s.save(2)
    k.keep(1)
    Tools.make(1)
  }
  private def helper(x: Int): Unit = {}
}
""",
        "Store.scala": """\
package app.data
class Store { def save(x: Int): Unit = {} }
trait Keeper { def keep(x: Int): Unit }
object Tools { def make(n: Int): Unit = {} }
""",
    }, """
Api.scala:5 save -> Store.scala:2 Store.save
Api.scala:6 helper -> Api.scala:12 Api.helper
Api.scala:7 Store -> Store.scala:2 Store
Api.scala:8 save -> Store.scala:2 Store.save
Api.scala:9 keep ~ Store.scala:3 Keeper.keep
Api.scala:10 make -> Store.scala:4 Tools.make
"""),
    "swift": ({
        "Sources/App/Api.swift": """\
class Api {
  let store: Store
  init(store: Store) { self.store = store }
  func run(k: Keeper, r: Redis) {
    store.save(1)
    helper(1)
    self.helper(2)
    let s = Store()
    s.save(2)
    Store.open()
    topLevel(1)
    k.keep(1)
    r.save(1)
  }
  private func helper(_ x: Int) {}
}
""",
        "Sources/App/Store.swift": """\
class Store { func save(_ x: Int) {} static func open() {} }
protocol Keeper { func keep(_ x: Int) }
func topLevel(_ x: Int) {}
""",
    }, """
Sources/App/Api.swift:5 save -> Sources/App/Store.swift:1 Store.save
Sources/App/Api.swift:6 helper -> Sources/App/Api.swift:15 Api.helper
Sources/App/Api.swift:7 helper -> Sources/App/Api.swift:15 Api.helper
Sources/App/Api.swift:8 Store -> Sources/App/Store.swift:1 Store
Sources/App/Api.swift:9 save -> Sources/App/Store.swift:1 Store.save
Sources/App/Api.swift:10 open -> Sources/App/Store.swift:1 Store.open
Sources/App/Api.swift:11 topLevel -> Sources/App/Store.swift:3 topLevel
Sources/App/Api.swift:12 keep ~ Sources/App/Store.swift:2 Keeper.keep
Sources/App/Api.swift:13 save
"""),
    "ruby": ({
        "api.rb": """\
require_relative "store"
module App
  class Api
    def initialize
      @store = Store.new
    end
    def run
      @store.save(1)
      helper(1)
      s = Store.new
      s.save(2)
      Store.open(1)
      top_level(1)
      Redis.open(1)
    end
    def helper(x); end
  end
end
""",
        "store.rb": """\
module App
  class Store
    def save(x); end
    def self.open; end
  end
end
def top_level(x); end
""",
    }, """
api.rb:5 Store -> store.rb:2 Store
api.rb:8 save -> store.rb:3 Store.save
api.rb:9 helper -> api.rb:16 Api.helper
api.rb:10 Store -> store.rb:2 Store
api.rb:11 save -> store.rb:3 Store.save
api.rb:12 open -> store.rb:4 Store.open
api.rb:13 top_level -> store.rb:7 top_level
api.rb:14 open
"""),
    "php": ({
        "Api.php": """\
<?php
namespace App\\Web;
use App\\Data\\Store;
use App\\Data\\Keeper;
use function App\\Data\\top_level;
class Api {
  private Store $store;
  public function __construct(private Keeper $keeper) { $this->store = new Store(); }
  public function run(Keeper $k, Redis $r) {
    $this->store->save(1);
    $this->helper(1);
    $s = new Store();
    $s->save(2);
    Store::open();
    self::helper(2);
    top_level(1);
    $k->keep(1);
    $r->save(1);
  }
  private function helper(int $x) {}
}
""",
        "Store.php": """\
<?php
namespace App\\Data;
class Store { public function save(int $x) {} public static function open() {} }
interface Keeper { public function keep(int $x); }
function top_level($x) {}
""",
    }, """
Api.php:8 Store -> Store.php:3 Store
Api.php:10 save -> Store.php:3 Store.save
Api.php:11 helper -> Api.php:20 Api.helper
Api.php:12 Store -> Store.php:3 Store
Api.php:13 save -> Store.php:3 Store.save
Api.php:14 open -> Store.php:3 Store.open
Api.php:15 helper -> Api.php:20 Api.helper
Api.php:16 top_level -> Store.php:5 top_level
Api.php:17 keep ~ Store.php:4 Keeper.keep
Api.php:18 save
"""),
    "shell": ({
        "lib.sh": """\
helper() { echo hi; }
""",
        "run.sh": """\
#!/usr/bin/env bash
source "$(dirname "$0")/lib.sh"
work() { helper 1; inner 2; }
inner() { grep x; }
work a
""",
    }, """
run.sh:3 helper -> lib.sh:1 helper
run.sh:3 inner -> run.sh:4 inner
run.sh:4 grep
run.sh:5 work -> run.sh:3 work
"""),
    "zig": ({
        "main.zig": """\
const std = @import("std");
const store = @import("store.zig");
const Store = @import("store.zig").Store;
pub const Api = struct {
    store: Store,
    pub fn run(self: *Api, n: u32) void {
        self.store.save(1);
        helper(n);
        store.open(2);
        self.more();
        std.open(1);
    }
    fn more(self: *Api) void { _ = self; }
};
fn helper(n: u32) void { _ = n; }
""",
        "store.zig": """\
pub const Store = struct { pub fn save(self: *Store, n: u32) void { _ = self; _ = n; } };
pub fn open(n: u32) void { _ = n; }
""",
    }, """
main.zig:7 save -> store.zig:1 Store.save
main.zig:8 helper -> main.zig:15 helper
main.zig:9 open -> store.zig:2 open
main.zig:10 more -> main.zig:13 Api.more
main.zig:11 open
"""),
    "java": ({
        "src/main/java/com/acme/app/Main.java": """\
package com.acme.app;

import static com.acme.util.Names.*;

import com.acme.store.*;
import com.acme.util.Clock;
import java.util.List;

public class Main {
    private final Store store;
    private final Clock clock;

    Main(Store store, Clock clock) {
        this.store = store;
        this.clock = clock;
    }

    void load(List<String> names) {
        for (String n : names) {
            store.put(normalize(n, "a", "b"), 2);
            store.put(n);
        }
        Store.Cursor cursor = new Store.Cursor();
        cursor.advance();
        clock.now();
        names.add("x");
    }

    public static void main(String[] args) {
        Main m = new Main(new Store(new Index()), System::nanoTime);
        m.load(List.of(args));
    }
}
""",
        "src/main/java/com/acme/store/Index.java": """\
package com.acme.store;

public class Index {
    public void add(String key, int weight) {
        System.out.println(key + weight);
    }
}
""",
        "src/main/java/com/acme/store/Store.java": """\
package com.acme.store;

public class Store {
    private final Index index;

    public Store(Index index) {
        this.index = index;
    }

    public void put(String key) {
        put(key, 1);
    }

    public void put(String key, int weight) {
        index.add(key, weight);
    }

    public static class Cursor {
        public boolean advance() {
            return true;
        }
    }
}
""",
        "src/main/java/com/acme/util/Clock.java": """\
package com.acme.util;

public interface Clock {
    long now();
}
""",
        "src/main/java/com/acme/util/Names.java": """\
package com.acme.util;

public final class Names {
    public static String normalize(String s, String... more) {
        return s.trim();
    }
}
""",
    }, """
src/main/java/com/acme/app/Main.java:20 normalize -> src/main/java/com/acme/util/Names.java:4 Names.normalize
src/main/java/com/acme/app/Main.java:20 put -> src/main/java/com/acme/store/Store.java:14 Store.put
src/main/java/com/acme/app/Main.java:21 put -> src/main/java/com/acme/store/Store.java:10 Store.put
src/main/java/com/acme/app/Main.java:23 Cursor -> src/main/java/com/acme/store/Store.java:18 Cursor
src/main/java/com/acme/app/Main.java:24 advance -> src/main/java/com/acme/store/Store.java:19 Cursor.advance
src/main/java/com/acme/app/Main.java:25 now
src/main/java/com/acme/app/Main.java:26 add
src/main/java/com/acme/app/Main.java:30 Index -> src/main/java/com/acme/store/Index.java:3 Index
src/main/java/com/acme/app/Main.java:30 Main -> src/main/java/com/acme/app/Main.java:9 Main
src/main/java/com/acme/app/Main.java:30 Store -> src/main/java/com/acme/store/Store.java:3 Store
src/main/java/com/acme/app/Main.java:31 load -> src/main/java/com/acme/app/Main.java:18 Main.load
src/main/java/com/acme/app/Main.java:31 of
src/main/java/com/acme/store/Store.java:11 put -> src/main/java/com/acme/store/Store.java:14 Store.put
src/main/java/com/acme/store/Store.java:15 add -> src/main/java/com/acme/store/Index.java:4 Index.add
"""),
    "bun": ({
        "bunfig.toml": """\
[test]
preload = ["./setup.ts"]
""",
        "package.json": """\
{
  "name": "shop",
  "scripts": {
    "dev": "bun --watch run src/server.ts",
    "build": "bun build src/server.ts --outdir out",
    "test": "bun test"
  },
  "workspaces": ["packages/*"]
}
""",
        "packages/core/package.json": """\
{ "name": "@shop/core", "module": "src/index.ts" }
""",
        "packages/core/src/cart.ts": """\
export class Cart {
  total(prices: number[]): number {
    return prices.reduce((a, b) => a + b, 0);
  }
}
""",
        "packages/core/src/index.ts": """\
export { Cart } from "./cart";
""",
        "src/lib/db.ts": """\
import { Database } from "bun:sqlite";

export function openDatabase(path: string): Database {
  return new Database(path);
}
""",
        "src/routes/orders.ts": """\
import { Cart } from "@shop/core";
import { openDatabase } from "#lib/db";

export function listOrders(): Response {
  const db = openDatabase(Bun.env.SHOP_DB ?? "shop.db");
  const cart = new Cart();
  return Response.json({ total: cart.total([1, 2]), rows: db.query("select 1").all() });
}
""",
        "src/server.test.ts": """\
import { expect, test } from "bun:test";
import { listOrders } from "./routes/orders";

test("orders", () => { expect(listOrders()).toBeDefined(); });
""",
        "src/server.ts": """\
#!/usr/bin/env bun
import { listOrders } from "@/routes/orders";
import { openDatabase } from "src/lib/db";

openDatabase(":memory:");

const server = Bun.serve({
  port: Number(import.meta.env.SHOP_PORT ?? 3000),
  routes: {
    "/api/orders": { GET: () => listOrders() },
    "/health": new Response("ok"),
  },
  fetch(req) {
    const url = new URL(req.url);
    if (url.pathname === "/legacy") return listOrders();
    return new Response("no", { status: 404 });
  },
});
""",
        "tsconfig.json": """\
{
  // paths for the editor and for Bun
  "compilerOptions": {
    "baseUrl": ".",
    "paths": {
      "#lib/*": ["./src/lib/*"], /* the library */
      "@/*": ["src/*"],
    },
  },
}
""",
    }, """
src/server.ts:5 openDatabase -> src/lib/db.ts:3 openDatabase
src/server.ts:7 serve
src/server.ts:8 Number
src/server.ts:10 listOrders -> src/routes/orders.ts:4 listOrders
src/server.ts:11 Response
src/server.ts:14 URL
src/server.ts:15 listOrders -> src/routes/orders.ts:4 listOrders
src/server.ts:16 Response
src/routes/orders.ts:5 openDatabase -> src/lib/db.ts:3 openDatabase
src/routes/orders.ts:6 Cart -> packages/core/src/cart.ts:1 Cart
src/routes/orders.ts:7 all
src/routes/orders.ts:7 json
src/routes/orders.ts:7 query
src/routes/orders.ts:7 total -> packages/core/src/cart.ts:2 Cart.total
"""),
}


@pytest.mark.parametrize("name", LANGUAGES)
def test_calls(tmp_path, name):
    files, want = LANGUAGES[name]
    for p, text in files.items():
        (tmp_path / p).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / p).write_text(text)
    x = syntax.index(repo.inventory(tmp_path))
    got = set()
    for c in x.calls:
        to = x.defs[c.to] if c.how else None
        got.add(f"{c.path}:{c.line} {c.name}" + (f" {'->' if c.how == syntax.PROVED else '~'} {to.path}:{to.start} {to.label}" if to else ""))
    paths = {row.split(":")[0] for row in want.split("\n") if row}
    assert {row for row in got if row.split(":")[0] in paths} == {row for row in want.split("\n") if row}


def test_bun_entries_and_routes(tmp_path):
    for p, text in LANGUAGES["bun"][0].items():
        (tmp_path / p).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / p).write_text(text)
    r = repo.inventory(tmp_path)
    got = {(x["kind"], x["name"], x["at"], x["target"]) for x in repo.entries(r)}
    assert ("run", "dev", "package.json:4", "src/server.ts") in got and ("script", "server.ts (bun)", "src/server.ts:1", "") in got
    s = repo.surfaces(r)
    assert dict(s["HTTP route"]) == {"/api/orders": "src/server.ts:10", "/health": "src/server.ts:11", "/legacy": "src/server.ts:15"}
    assert {k for k, _ in s["environment"]} == {"SHOP_DB", "SHOP_PORT"}


def test_the_nearest_tsconfig_and_one_that_it_extends(tmp_path):
    files = {
        "tsconfig.base.json": '{"compilerOptions": {"paths": {"~core/*": ["packages/core/src/*"]}}}',
        "apps/web/tsconfig.json": '{"extends": "../../tsconfig.base.json", "compilerOptions": {"strict": true}}',
        "apps/web/src/main.ts": "import { boot } from '~core/boot';\nimport { gone } from '~core/gone';\n\nboot();\ngone();\n",
        "packages/core/src/boot.ts": "export function boot() {}\nexport function gone() {}\n",
    }
    for p, text in files.items():
        (tmp_path / p).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / p).write_text(text)
    x = syntax.index(repo.inventory(tmp_path))
    assert [(c.name, c.how) for c in x.calls] == [("boot", "proved"), ("gone", "")]


def _traps():
    """Small projects in which a match by name is wrong. After +++ are the only calls that are proved."""
    for case in re.split(r"^=== ", (Path(__file__).parent / "traps.txt").read_text(), flags=re.MULTILINE)[1:]:
        head, _, rest = case.partition("\n")
        body, _, want = rest.partition("\n+++\n")
        files = {p.partition("\n")[0]: p.partition("\n")[2].rstrip("\n") + "\n" for p in re.split(r"^--- ", body, flags=re.MULTILINE)[1:]}
        yield pytest.param(files, set(want.split("\n")) - {""}, id=head.split(" ")[0])


@pytest.mark.parametrize("files, want", list(_traps()))
def test_what_a_name_does_not_prove(tmp_path, files, want):
    for p, text in files.items():
        (tmp_path / p).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / p).write_text(text)
    x = syntax.index(repo.inventory(tmp_path))
    assert {f"{c.path}:{c.line} {c.name} -> {x.defs[c.to].path}:{x.defs[c.to].start} {x.defs[c.to].label}" for c in x.calls if c.how == syntax.PROVED} == want
