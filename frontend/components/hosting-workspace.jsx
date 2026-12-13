"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import BrandLink from "@/components/brand-link";
import {
  Boxes, ChevronRight, Database, Folder, FolderPen, FolderTree, Gauge, Globe2,
  Layers3, LayoutTemplate, Network, ShieldCheck,
} from "lucide-react";
import { useI18n } from "@/components/locale-provider";
import ProjectWorkspace from '@/components/project-workspace'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardFooter } from '@/components/ui/card'
import { Separator } from '@/components/ui/separator'
import DomainsPanel from './management/domains-panel'
import ZonesPanel from './management/zones-panel'
import MySQLPanel from './management/mysql-panel'
import { UserDatabasesPanel } from './management/project-database-field'
import CatalogPanel from './management/catalog-panel'
import ProjectsPanel, { ProjectPagePanel } from './management/projects-panel'
import OwnedDomainsPanel from './management/owned-domains-panel'
import WorkspaceSummary from './management/workspace-summary'
import { ownedDomainsEnabled } from '@/lib/hosting-api'
import { dashboardPath } from '@/lib/workspace-routes.mjs'

const catalogSections = ['templates', 'categories', 'technologies']
const workspaceGroup = ['manage.workspaceGroup', [
  ['summary', Gauge], ['projects', Folder], ['myDatabases', Database],
  ...(ownedDomainsEnabled ? [['ownedDomains', Globe2]] : []), ['drafts', FolderPen],
]]

export default function HostingWorkspace({ user, route }) {
  const { href, t } = useI18n()
  const router = useRouter()
  const [busy, setBusy] = useState(false)
  function go(next, create = false) {
    router.push(href(create ? '/dashboard/projects/new' : dashboardPath(next)))
  }
  const groups = user.is_staff
    ? [
        ['catalog.group', [['templates', LayoutTemplate], ['categories', FolderTree], ['technologies', Boxes]]],
        [
          'manage.domainsGroup',
          [
            ['domains', Globe2],
            ['subdomains', Layers3],
            ['zones', Network],
          ],
        ],
        ['manage.databasesGroup', [['mysql', Database]]],
        workspaceGroup,
      ]
    : [workspaceGroup]

  const allowed = groups.some(([, items]) => items.some(([id]) => id === route.section))
  const section = allowed ? route.section : 'summary'
  useEffect(() => {
    if (!allowed) router.replace(href('/dashboard'))
  }, [allowed, href, router])

  return (
    <div className='mt-3 grid min-w-0 items-start gap-3 lg:block'>
      <Card className='gap-0 py-0 shadow-xs lg:fixed lg:inset-y-0 lg:start-0 lg:z-40 lg:h-dvh lg:w-56 lg:rounded-none lg:border-0 lg:border-e lg:shadow-none'>
        <div className="hidden h-[65px] shrink-0 items-center border-b px-4 lg:flex">
          <BrandLink />
        </div>
        <CardContent className='p-2 lg:min-h-0 lg:flex-1 lg:overflow-y-auto'>
          <nav
            aria-label={t('manage.navigation')}
            className='flex flex-wrap gap-x-3 gap-y-3 lg:block'
          >
            {groups.map(([label, items], index) => (
              <div key={label} className={index ? 'lg:mt-4' : ''}>
                <p className='mb-1.5 px-2 text-[11px] font-medium uppercase tracking-wider text-muted-foreground'>
                  {t(label)}
                </p>
                <div className='flex flex-wrap gap-1 lg:block lg:space-y-1'>
                  {items.map(([id, Icon]) => (
                    <Button
                      key={id}
                      variant={section === id ? 'secondary' : 'ghost'}
                      asChild
                      className={`h-10 justify-start rounded-md px-2.5 text-sm font-normal sm:h-10 lg:w-full ${section === id ? 'bg-accent text-accent-foreground' : 'text-muted-foreground'}`}
                    >
                      <Link href={href(dashboardPath(id))} aria-current={section === id ? 'page' : undefined}
                        aria-disabled={busy || undefined} tabIndex={busy ? -1 : undefined}
                        onClick={event => { if (busy) event.preventDefault() }}>
                        <Icon className='size-4' />
                        {t(`manage.${id}`)}
                        {section === id && (
                          <ChevronRight className='ms-auto hidden size-3.5 rtl:rotate-180 lg:block' />
                        )}
                      </Link>
                    </Button>
                  ))}
                </div>
              </div>
            ))}
          </nav>
        </CardContent>
        <Separator />
        <CardFooter className='shrink-0 gap-2 px-3 py-3'>
          <span className='flex size-7 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-semibold'>
            {(user.email || 'F').slice(0, 1).toUpperCase()}
          </span>
          <p
            className='min-w-0 truncate text-xs text-muted-foreground'
            dir='ltr'
          >
            {user.email}
          </p>
        </CardFooter>
      </Card>
      <div className='min-w-0'>
        <div className='mb-2 flex flex-wrap items-center gap-2 text-xs text-muted-foreground'>
          <span>{t('manage.consoleTitle')}</span>
          <ChevronRight className='size-3 rtl:rotate-180' />
          <span className='font-medium text-foreground'>
            {t(`manage.${section}`)}
          </span>
          {['domains', 'subdomains', 'zones', 'mysql'].includes(section) && (
            <Badge
              variant='outline'
              className='ms-auto gap-1.5 border-teal-200 bg-teal-50 font-normal text-teal-800'
            >
              <ShieldCheck className='size-3' />
              {t('manage.live')}
            </Badge>
          )}
        </div>

        {section === 'drafts' ? (
          <ProjectWorkspace user={user} />
        ) : section === 'summary' ? (
          <WorkspaceSummary go={go} />
        ) : section === 'projects' ? (
          route.uuid
            ? <ProjectPagePanel key={route.uuid} user={user} uuid={route.uuid} tab={route.tab} onBusy={setBusy} busy={busy} />
            : <ProjectsPanel onBusy={setBusy} create={route.create} />
        ) : section === 'ownedDomains' && ownedDomainsEnabled ? (
          <OwnedDomainsPanel onBusy={setBusy} />
        ) : section === 'myDatabases' ? (
          <UserDatabasesPanel onBusy={setBusy} />
        ) : user.is_staff && catalogSections.includes(section) ? (
          <CatalogPanel key={section} kind={section} onBusy={setBusy} />
        ) : section === 'zones' ? (
          <ZonesPanel onBusy={setBusy} />
        ) : section === 'mysql' ? (
          <MySQLPanel onBusy={setBusy} />
        ) : (
          <DomainsPanel
            key={section}
            subdomains={section === 'subdomains'}
            onBusy={setBusy}
          />
        )}
      </div>
    </div>
  )
}
